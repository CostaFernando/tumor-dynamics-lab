"""Functional prediction, guarded acquisition and independent evaluation."""

import math
import random
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.feature_extraction import DictVectorizer
from .screening_data import DoseMatrix, DoseResponse, ScreeningSnapshot
from .screening_models import (
    CampaignConfig,
    MatrixPrediction,
    RecoveryPoint,
    StrategyTrace,
    FinalEvaluation,
)

PREDICTOR_SETTINGS = dict(
    n_estimators=24, max_depth=8, min_samples_leaf=1, bootstrap=True, n_jobs=1
)


def eligible(d: DoseResponse, c: CampaignConfig) -> bool:
    # A molar restriction cannot silently compare mass concentrations to molarity.
    return c.max_molar is None or (
        d.unit_a == d.unit_b == "M" and max(d.dose_a, d.dose_b) <= c.max_molar
    )


def features(d: DoseResponse, cell: str) -> dict[str, float]:
    result = {f"cell:{cell}": 1.0}
    for drug, dose, unit in sorted(
        ((d.drug_a, d.dose_a, d.unit_a), (d.drug_b, d.dose_b, d.unit_b))
    ):
        result[f"drug:{drug}"] = 1.0
        result[f"log-dose:{drug}:{unit}"] = math.log10(max(dose, 1e-15))
    return result


def partition(
    s: ScreeningSnapshot, c: CampaignConfig, seed: int
) -> dict[str, list[str]]:
    pairs = sorted({m.pair for m in s.matrices if any(eligible(d, c) for d in m.doses)})
    random.Random(c.seed).shuffle(pairs)
    if len(pairs) < 5:
        raise ValueError(
            "At least five eligible pairs are required for four disjoint roles"
        )
    counts = [max(1, int(len(pairs) * f)) for f in c.fractions[:3]]
    if sum(counts) >= len(pairs):
        raise ValueError("Partition fractions leave no final evaluation pairs")
    # Every seed shares the same final oracle. Otherwise another seed's initial
    # or acquired evidence could expose a nominally reserved final response.
    final_pairs = pairs[sum(counts) :]
    pairs = pairs[: sum(counts)]
    random.Random(seed).shuffle(pairs)
    # Identity-only coverage heuristic: favor a broad initial drug panel without
    # inspecting any response. Uncovered identities remain explicit diagnostics.
    initial = []
    uncovered = {drug for pair in pairs for drug in pair.split(":")}
    remaining = list(pairs)
    for _ in range(counts[0]):
        best = max(remaining, key=lambda pair: len(set(pair.split(":")) & uncovered))
        initial.append(best)
        remaining.remove(best)
        uncovered -= set(best.split(":"))
    pairs = initial + remaining
    start = 0
    result = {}
    for role, count in zip(("initial", "acquisition", "validation"), counts):
        result[role] = pairs[start : start + count]
        start += count
    result["final"] = final_pairs
    return result


def matrices_for(
    s: ScreeningSnapshot, pairs: list[str], c: CampaignConfig
) -> list[DoseMatrix]:
    chosen = set(pairs)
    return [
        m
        for m in s.matrices
        if m.pair in chosen and any(eligible(d, c) for d in m.doses)
    ]


def measurement_ids(matrices: list[DoseMatrix]) -> set[str]:
    # Shared single-agent references are charged once, regardless of matrix reuse.
    return {d.id for m in matrices for d in [*m.doses, *m.single_agents]}


def training_matrices(
    s: ScreeningSnapshot, t: StrategyTrace, c: CampaignConfig
) -> list[DoseMatrix]:
    selected = set(t.acquired)
    return [
        m for m in s.matrices if m.pair in t.partitions["initial"] or m.id in selected
    ]


class ResponseEnsemble:
    def __init__(self, matrices: list[DoseMatrix], c: CampaignConfig, seed: int):
        rows = [(m, d) for m in matrices for d in m.doses if eligible(d, c)]
        if not rows:
            raise ValueError("No admissible initial measurements")
        self.drugs = {drug for _, d in rows for drug in (d.drug_a, d.drug_b)}
        self.cells = {m.cell for m, _ in rows}
        self.encoder = DictVectorizer()
        x = self.encoder.fit_transform([features(d, m.cell) for m, d in rows]).toarray()
        self.model = RandomForestRegressor(**PREDICTOR_SETTINGS, random_state=seed)
        self.model.fit(x, [d.response for _, d in rows])

    def dose_predictions(self, m: DoseMatrix, c: CampaignConfig):
        doses = [d for d in m.doses if eligible(d, c)]
        x = self.encoder.transform([features(d, m.cell) for d in doses]).toarray()
        trees = np.asarray([tree.predict(x) for tree in self.model.estimators_])
        return doses, trees.mean(axis=0), trees.std(axis=0)

    def rank(
        self, matrices: list[DoseMatrix], c: CampaignConfig
    ) -> list[MatrixPrediction]:
        result = []
        for m in matrices:
            doses, means, spreads = self.dose_predictions(m, c)
            best = int(np.argmin(means))
            d = doses[best]
            result.append(
                MatrixPrediction(
                    matrix_id=m.id,
                    pair=m.pair,
                    cell=m.cell,
                    predicted_growth=float(means[best]),
                    disagreement=float(np.mean(spreads)),
                    dose_a=d.dose_a,
                    dose_b=d.dose_b,
                    unit_a=d.unit_a,
                    unit_b=d.unit_b,
                    unseen_drugs=sorted({d.drug_a, d.drug_b} - self.drugs),
                    unseen_cell=m.cell not in self.cells,
                )
            )
        return sorted(result, key=lambda r: (r.predicted_growth, r.matrix_id))


def single_benefit(m: DoseMatrix, p: MatrixPrediction) -> float | None:
    # Match both monotherapies in the same source context and exact dose/unit.
    matches = []
    for drug, dose, unit in zip(
        m.pair.split(":"), (p.dose_a, p.dose_b), (p.unit_a, p.unit_b)
    ):
        values = []
        for d in m.single_agents:
            if (
                d.drug_a == drug
                and d.dose_a == dose
                and d.unit_a == unit
                and d.dose_b == 0
            ):
                values.append(d.response)
            if (
                d.drug_b == drug
                and d.dose_b == dose
                and d.unit_b == unit
                and d.dose_a == 0
            ):
                values.append(d.response)
        if not values:
            return None
        matches.append(float(np.mean(values)))
    observed = [
        d.response
        for d in m.doses
        if (d.dose_a, d.dose_b, d.unit_a, d.unit_b)
        == (p.dose_a, p.dose_b, p.unit_a, p.unit_b)
    ]
    return min(matches) - float(np.mean(observed)) if observed else None


def evaluate(
    model: ResponseEnsemble,
    matrices: list[DoseMatrix],
    c: CampaignConfig,
    *,
    round: int,
    budget: int,
    acquired: int,
    selected: list[str],
) -> RecoveryPoint:
    ranking = model.rank(matrices, c)
    by_id = {m.id: m for m in matrices}
    effective = {
        m.id
        for m in matrices
        if min(d.response for d in m.doses if eligible(d, c)) <= c.efficacy_threshold
    }
    top = ranking[: c.top_k]
    hits = sum(p.matrix_id in effective for p in top)
    errors = []
    covered = []
    spreads = []
    for m in matrices:
        doses, means, stds = model.dose_predictions(m, c)
        for d, mean, std in zip(doses, means, stds):
            errors.append(abs(d.response - float(mean)))
            covered.append(abs(d.response - float(mean)) <= 1.96 * float(std))
            spreads.append(float(std))
    for p in ranking:
        p.single_agent_benefit = single_benefit(by_id[p.matrix_id], p)
    return RecoveryPoint(
        round=round,
        budget=budget,
        acquired_matrices=acquired,
        selected=selected,
        recall=hits / len(effective) if effective else None,
        precision=hits / len(top) if top else 0.0,
        effective_count=len(effective),
        mae=float(np.mean(errors)),
        descriptive_coverage=float(np.mean(covered)),
        mean_disagreement=float(np.mean(spreads)),
        ranking=ranking,
    )


def step_trace(
    s: ScreeningSnapshot, t: StrategyTrace, c: CampaignConfig
) -> StrategyTrace:
    t = t.model_copy(deep=True)
    known = training_matrices(s, t, c)
    spent = measurement_ids(known)
    model = ResponseEnsemble(known, c, t.seed)
    validation = matrices_for(s, t.partitions["validation"], c)
    if not t.points:
        t.points.append(
            evaluate(
                model,
                validation,
                c,
                round=0,
                budget=len(spent),
                acquired=0,
                selected=[],
            )
        )
    pool = [
        m
        for m in matrices_for(s, t.partitions["acquisition"], c)
        if m.id not in t.acquired
    ]
    affordable = [
        m for m in pool if len(spent | measurement_ids([m])) <= c.max_measurements
    ]
    if len(t.acquired) >= c.rounds or not affordable:
        t.stop_reason = (
            "round limit"
            if len(t.acquired) >= c.rounds
            else ("budget exhausted" if pool else "pool exhausted")
        )
        return t
    if t.strategy == "random":
        chosen = random.Random(t.seed + len(t.acquired) * 7919).choice(affordable)
    else:
        predictions = model.rank(affordable, c)
        best = min(predictions, key=lambda p: (-p.disagreement, p.matrix_id))
        chosen = next(m for m in affordable if m.id == best.matrix_id)
    t.acquired.append(chosen.id)
    known.append(chosen)
    spent |= measurement_ids([chosen])
    updated = ResponseEnsemble(known, c, t.seed)
    t.points.append(
        evaluate(
            updated,
            validation,
            c,
            round=len(t.acquired),
            budget=len(spent),
            acquired=len(t.acquired),
            selected=[chosen.id],
        )
    )
    t.points[-1].selected_matrices = [chosen]
    remaining = [m for m in pool if m.id != chosen.id]
    if len(t.acquired) >= c.rounds:
        t.stop_reason = "round limit"
    elif not remaining:
        t.stop_reason = "pool exhausted"
    elif not any(
        len(spent | measurement_ids([m])) <= c.max_measurements for m in remaining
    ):
        t.stop_reason = "budget exhausted"
    return t


def normalized_auc(points: list[RecoveryPoint], start: int, end: int) -> float | None:
    if end <= start or any(p.recall is None for p in points):
        return None
    # Right-continuous step curve: a new score is available only after its acquisition cost.
    area = 0.0
    for index, p in enumerate(points):
        left = max(start, p.budget)
        right = min(end, points[index + 1].budget if index + 1 < len(points) else end)
        if right > left:
            area += (right - left) * p.recall
    return area / (end - start)


def final_evaluations(
    s: ScreeningSnapshot, traces: list[StrategyTrace], c: CampaignConfig
) -> list[FinalEvaluation]:
    results = []
    for t in traces:
        partner = next(
            other
            for other in traces
            if other.seed == t.seed and other.strategy != t.strategy
        )
        start = max(t.points[0].budget, partner.points[0].budget)
        end = min(t.points[-1].budget, partner.points[-1].budget)
        points = []
        for index, old in enumerate(t.points):
            replay = t.model_copy(update={"acquired": t.acquired[:index]})
            model = ResponseEnsemble(training_matrices(s, replay, c), c, t.seed)
            points.append(
                evaluate(
                    model,
                    matrices_for(s, t.partitions["final"], c),
                    c,
                    round=old.round,
                    budget=old.budget,
                    acquired=old.acquired_matrices,
                    selected=old.selected,
                )
            )
            points[-1].selected_matrices = old.selected_matrices
        results.append(
            FinalEvaluation(
                seed=t.seed,
                strategy=t.strategy,
                points=points,
                normalized_auc=normalized_auc(points, start, end),
                common_budget_start=start,
                common_budget_end=end,
            )
        )
    return results
