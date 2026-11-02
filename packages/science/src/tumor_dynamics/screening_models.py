"""Versioned screening protocol and public campaign evidence."""

from typing import Literal
from pydantic import Field, model_validator
from .models import Model
from .screening_data import Digest, DoseMatrix


class CampaignConfig(Model):
    snapshot_id: Digest
    mode: Literal["automatic", "step"] = "automatic"
    rounds: int = Field(default=10, ge=1, le=100)
    seeds: int = Field(default=5, ge=1, le=10)
    seed: int = Field(default=2026, ge=0, le=2**30)
    efficacy_threshold: float = 50.0
    top_k: int = Field(default=10, ge=1, le=1000)
    max_measurements: int = Field(default=10000, ge=1, le=1000000)
    max_molar: float | None = Field(default=None, gt=0)
    # Fractions are applied to unordered pairs, never to response rows.
    fractions: list[float] = Field(default_factory=lambda: [0.2, 0.4, 0.2, 0.2])

    @model_validator(mode="after")
    def valid_fractions(self):
        if (
            len(self.fractions) != 4
            or any(x <= 0 for x in self.fractions)
            or abs(sum(self.fractions) - 1) > 1e-8
        ):
            raise ValueError("Four positive partition fractions must sum to one")
        return self


class MatrixPrediction(Model):
    matrix_id: str
    pair: str
    cell: str
    predicted_growth: float
    disagreement: float
    dose_a: float
    dose_b: float
    unit_a: str
    unit_b: str
    unseen_drugs: list[str]
    unseen_cell: bool
    single_agent_benefit: float | None = None


class RecoveryPoint(Model):
    round: int
    budget: int
    acquired_matrices: int
    selected: list[str]
    selected_matrices: list[DoseMatrix] = Field(default_factory=list)
    recall: float | None
    precision: float
    effective_count: int
    mae: float
    descriptive_coverage: float
    mean_disagreement: float
    ranking: list[MatrixPrediction]


class StrategyTrace(Model):
    seed: int
    strategy: Literal["uncertainty", "random"]
    partitions: dict[str, list[str]]
    acquired: list[str] = Field(default_factory=list)
    points: list[RecoveryPoint] = Field(default_factory=list)
    stop_reason: str | None = None


class FinalEvaluation(Model):
    seed: int
    strategy: str
    points: list[RecoveryPoint]
    normalized_auc: float | None
    common_budget_start: int
    common_budget_end: int


class CampaignRecord(Model):
    id: str
    configuration: CampaignConfig
    status: Literal[
        "queued", "running", "waiting", "completed", "finalized", "failed", "cancelled"
    ]
    created_at: str
    method_version: str = "identity-random-forest-v1"
    software_version: str = "0.2.0"
    protocol_version: str = "legacy-unverified"
    runtime_versions: dict[str, str] = Field(default_factory=dict)
    method_settings: dict[str, int | bool] = Field(default_factory=dict)
    traces: list[StrategyTrace]
    final_results: list[FinalEvaluation] | None = None
    paired_auc_differences: list[float] | None = None
    mean_paired_auc_difference: float | None = None
    error: str | None = None
