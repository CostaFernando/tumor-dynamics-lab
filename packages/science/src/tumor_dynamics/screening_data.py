"""ALMANAC source adapter and immutable screening snapshots, independent of HTTP."""

from contextlib import contextmanager
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Annotated
from zipfile import ZipFile
from pydantic import Field
from .models import Model
from .storage import Store

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
SOURCE_URL = "https://wiki.nci.nih.gov/download/attachments/338237347/ComboDrugGrowth_Nov2017.zip"


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            default=lambda v: v.model_dump(mode="json"),
        ).encode()
    ).hexdigest()


class DoseResponse(Model):
    id: str
    drug_a: str
    drug_b: str
    dose_a: float
    dose_b: float
    unit_a: str
    unit_b: str
    response: float
    metadata: dict[str, str]


class DoseMatrix(Model):
    id: str
    pair: str
    cell: str
    study: str
    laboratory: str
    plate: str
    doses: list[DoseResponse]
    single_agents: list[DoseResponse] = Field(default_factory=list)


class ScreeningSnapshot(Model):
    id: Digest
    name: str
    synthetic: bool
    source_sha256: Digest
    source_url: str
    matrices: list[DoseMatrix]
    audit: dict[str, int]
    limitations: list[str]


class ScreeningSummary(Model):
    id: Digest
    name: str
    synthetic: bool
    source_sha256: Digest
    source_url: str
    matrix_count: int
    pair_count: int
    cells: list[str]
    audit: dict[str, int]
    limitations: list[str]


class ScreeningStore:
    def __init__(self, store: Store):
        self.store = store
        self.folder = store.root / "screening"
        self.folder.mkdir(exist_ok=True)
        with store.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS screening_snapshots (id TEXT PRIMARY KEY)"
            )

    def save(self, data: dict) -> ScreeningSnapshot:
        identity = digest(data)
        snapshot = ScreeningSnapshot(id=identity, **data)
        path = self.folder / f"{identity}.json"
        content = snapshot.model_dump_json()
        try:
            with path.open("x") as f:
                f.write(content)
            path.chmod(0o444)
        except FileExistsError:
            if path.read_text() != content:
                raise ValueError("Screening snapshot identity mismatch")
        with self.store.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO screening_snapshots VALUES (?)", (identity,)
            )
        return snapshot

    def get(self, identity: str) -> ScreeningSnapshot:
        with self.store.connect() as db:
            if (
                db.execute(
                    "SELECT id FROM screening_snapshots WHERE id=?", (identity,)
                ).fetchone()
                is None
            ):
                raise KeyError("Screening snapshot not found")
        snapshot = ScreeningSnapshot.model_validate_json(
            (self.folder / f"{identity}.json").read_bytes()
        )
        if digest(snapshot.model_dump(exclude={"id"})) != identity:
            raise ValueError("Screening snapshot checksum mismatch")
        return snapshot

    def summaries(self) -> list[ScreeningSummary]:
        with self.store.connect() as db:
            ids = [
                r["id"]
                for r in db.execute("SELECT id FROM screening_snapshots ORDER BY id")
            ]
        return [summarize(self.get(i)) for i in ids]


def summarize(s: ScreeningSnapshot) -> ScreeningSummary:
    return ScreeningSummary(
        **s.model_dump(exclude={"matrices"}),
        matrix_count=len(s.matrices),
        pair_count=len({m.pair for m in s.matrices}),
        cells=sorted({m.cell for m in s.matrices}),
    )


@contextmanager
def source_rows(path: Path):
    if path.suffix.lower() == ".zip":
        with ZipFile(path) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
            if len(names) != 1:
                raise ValueError("Expected exactly one CSV in ALMANAC archive")
            with archive.open(names[0]) as raw:
                with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
                    yield csv.DictReader(stream)
    else:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield csv.DictReader(stream)


def import_almanac(
    path: Path | str,
    store: Store,
    *,
    cells: list[str] | None = None,
    drugs: list[str] | None = None,
    max_pairs: int = 100,
    synthetic: bool = False,
) -> ScreeningSnapshot:
    """Stream source; choose pairs by source identity/order, never by response."""
    if not 5 <= max_pairs <= 10000:
        raise ValueError("max_pairs must be between 5 and 10000")
    path = Path(path)
    with path.open("rb") as f:
        source_hash = hashlib.file_digest(f, "sha256").hexdigest()
    matrices: dict[tuple, DoseMatrix] = {}
    singles: dict[tuple, list[DoseResponse]] = {}
    selected = set()
    seen = set()
    audit = dict(
        source_rows=0,
        selected_rows=0,
        excluded_invalid=0,
        excluded_malformed=0,
        duplicate_rows=0,
        single_agent_rows=0,
    )
    required = {
        "COMBODRUGSEQ",
        "SCREENER",
        "STUDY",
        "PLATE",
        "CELLNAME",
        "NSC1",
        "NSC2",
        "CONC1",
        "CONC2",
        "CONCUNIT1",
        "CONCUNIT2",
        "CONCINDEX1",
        "CONCINDEX2",
        "PERCENTGROWTH",
        "VALID",
    }
    with source_rows(path) as rows:
        if not required.issubset(set(rows.fieldnames or [])):
            raise ValueError("Missing required ALMANAC columns")
        for raw in rows:
            audit["source_rows"] += 1
            r = {k: (v or "").strip() for k, v in raw.items() if k is not None}
            if cells and r["CELLNAME"] not in cells:
                continue
            if r["VALID"] != "Y":
                audit["excluded_invalid"] += 1
                continue
            try:
                single = r["CONCINDEX1"] == "0" or r["CONCINDEX2"] == "0"
                a, b = r["NSC1"], r["NSC2"]
                da = 0.0 if r["CONCINDEX1"] == "0" else float(r["CONC1"])
                db = 0.0 if r["CONCINDEX2"] == "0" else float(r["CONC2"])
                response = float(r["PERCENTGROWTH"])
                if (
                    (not single and (not a or not b))
                    or not r["CELLNAME"]
                    or not r["STUDY"]
                ):
                    raise ValueError("Missing identity")
                if (
                    not all(math.isfinite(v) for v in (da, db, response))
                    or da < 0
                    or db < 0
                ):
                    raise ValueError("Invalid measurement")
                if drugs and any(
                    drug not in drugs for drug, dose in ((a, da), (b, db)) if dose > 0
                ):
                    continue
                if not single and (da <= 0 or db <= 0):
                    raise ValueError("Combination requires positive doses")
                ua, ub = r["CONCUNIT1"], r["CONCUNIT2"]
                if any(
                    unit not in ("M", "u")
                    for dose, unit in ((da, ua), (db, ub))
                    if dose > 0
                ):
                    raise ValueError("Unsupported concentration units")
            except (ValueError, KeyError):
                audit["excluded_malformed"] += 1
                continue
            identity = digest([source_hash, r])
            if identity in seen:
                audit["duplicate_rows"] += 1
                continue
            # Only selected rows are retained; the large source is never loaded in memory.
            pair = ":".join(sorted((a, b)))
            if not single:
                if pair not in selected and len(selected) >= max_pairs:
                    continue
                selected.add(pair)
            if a > b:
                a, b, da, db, ua, ub = b, a, db, da, ub, ua
            dose = DoseResponse(
                id=identity,
                drug_a=a,
                drug_b=b,
                dose_a=da,
                dose_b=db,
                unit_a=ua,
                unit_b=ub,
                response=response,
                metadata=r,
            )
            context = (r["SCREENER"], r["STUDY"], r["CELLNAME"])
            if single:
                seen.add(identity)
                singles.setdefault(context, []).append(dose)
                audit["single_agent_rows"] += 1
                continue
            seen.add(identity)
            key = (*context, pair)
            if key not in matrices:
                matrices[key] = DoseMatrix(
                    id=digest(key),
                    pair=pair,
                    cell=r["CELLNAME"],
                    study=r["STUDY"],
                    laboratory=r["SCREENER"],
                    plate=r["PLATE"],
                    doses=[],
                )
            matrices[key].doses.append(dose)
            audit["selected_rows"] += 1
            matrices[key].plate = ",".join(
                sorted({d.metadata["PLATE"] for d in matrices[key].doses})
            )
    for m in matrices.values():
        drugs = set(m.pair.split(":"))
        m.single_agents = [
            d
            for d in singles.get((m.laboratory, m.study, m.cell), [])
            if (d.drug_a in drugs and d.dose_a > 0)
            or (d.drug_b in drugs and d.dose_b > 0)
        ]
    if len(selected) < 5:
        raise ValueError("At least five measured drug pairs are required")
    return ScreeningStore(store).save(
        dict(
            name="Fictional screening fixture" if synthetic else "NCI-ALMANAC pilot",
            synthetic=synthetic,
            source_sha256=source_hash,
            source_url="synthetic fixture" if synthetic else SOURCE_URL,
            matrices=list(matrices.values()),
            audit=audit,
            limitations=[
                "Budget counts reported response measurements, not physical wells or money.",
                "Control and time-zero fields are aggregate references; unreported well costs are unknown.",
                "Drug sample identifiers are not biological replicate identifiers.",
                "Different dose grids have different opportunities to satisfy an efficacy threshold.",
                "Only measured candidates are eligible; clinical safety and admissibility are not established.",
            ],
        )
    )
