"""Persistent campaign public interface. Hidden source responses stay in Python."""

from datetime import datetime, timezone
import fcntl
import io
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import platform
from importlib.metadata import version
from .screening_data import ScreeningStore
from .screening_models import CampaignConfig, CampaignRecord, StrategyTrace
from .screening_engine import (
    partition,
    matrices_for,
    measurement_ids,
    step_trace,
    final_evaluations,
    training_matrices,
    PREDICTOR_SETTINGS,
)
from .storage import Store

PROTOCOL_VERSION = "shared-final-pair-holdout-v2"


def runtime_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "scikit-learn": version("scikit-learn"),
        "numpy": version("numpy"),
    }


class CampaignRepository:
    def __init__(self, store: Store):
        self.store = store
        self.snapshots = ScreeningStore(store)
        with store.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS screening_campaigns (id TEXT PRIMARY KEY,status TEXT NOT NULL,record TEXT NOT NULL)"
            )

    def create(self, c: CampaignConfig) -> CampaignRecord:
        s = self.snapshots.get(c.snapshot_id)
        traces = []
        for seed in range(c.seed, c.seed + c.seeds):
            parts = partition(s, c, seed)
            initial = matrices_for(s, parts["initial"], c)
            if len(measurement_ids(initial)) > c.max_measurements:
                raise ValueError(
                    "Measurement budget is smaller than initial training cost"
                )
            for strategy in ("uncertainty", "random"):
                traces.append(
                    StrategyTrace(seed=seed, strategy=strategy, partitions=parts)
                )
        record = CampaignRecord(
            id=uuid4().hex,
            configuration=c,
            status="queued",
            created_at=datetime.now(timezone.utc).isoformat(),
            traces=traces,
            protocol_version=PROTOCOL_VERSION,
            runtime_versions=runtime_versions(),
            method_settings=dict(PREDICTOR_SETTINGS),
        )
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO screening_campaigns VALUES (?,?,?)",
                (record.id, record.status, record.model_dump_json()),
            )
        return record

    def get(self, identity: str) -> CampaignRecord:
        with self.store.connect() as db:
            row = db.execute(
                "SELECT record FROM screening_campaigns WHERE id=?", (identity,)
            ).fetchone()
        if row is None:
            raise KeyError("Campaign not found")
        return CampaignRecord.model_validate_json(row["record"])

    def list(self) -> list[CampaignRecord]:
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT record FROM screening_campaigns ORDER BY rowid DESC"
            ).fetchall()
        return [CampaignRecord.model_validate_json(row["record"]) for row in rows]

    @staticmethod
    def write(db, record: CampaignRecord):
        db.execute(
            "UPDATE screening_campaigns SET status=?,record=? WHERE id=?",
            (record.status, record.model_dump_json(), record.id),
        )

    def transition(
        self, identity: str, allowed: tuple[str, ...], status: str
    ) -> CampaignRecord:
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT record FROM screening_campaigns WHERE id=?", (identity,)
            ).fetchone()
            if row is None:
                raise KeyError("Campaign not found")
            record = CampaignRecord.model_validate_json(row["record"])
            if record.status not in allowed:
                raise ValueError(f"Cannot change {record.status} campaign to {status}")
            record.status = status
            self.write(db, record)
        return record

    def advance(self, identity: str) -> CampaignRecord:
        return self.transition(identity, ("waiting",), "queued")

    def cancel(self, identity: str) -> CampaignRecord:
        return self.transition(identity, ("queued", "running", "waiting"), "cancelled")

    def retry(self, identity: str) -> CampaignRecord:
        record = self.get(identity)
        if record.status not in ("failed", "cancelled"):
            raise ValueError("Only failed or cancelled campaigns can be retried")
        return self.create(record.configuration)

    def recover_interrupted(self):
        with self.store.connect() as db:
            for row in db.execute(
                "SELECT record FROM screening_campaigns WHERE status='running'"
            ).fetchall():
                record = CampaignRecord.model_validate_json(row["record"])
                record.status = "failed"
                record.error = (
                    "Worker interrupted; retry creates a new reproducible attempt"
                )
                self.write(db, record)

    def process_next(self) -> str | None:
        # Public CLI/Python execution also has single-worker ownership.
        with (self.store.root / "screening-worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                raise RuntimeError(
                    "A screening worker already owns this storage"
                ) from e
            self.recover_interrupted()
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    "SELECT record FROM screening_campaigns WHERE status='queued' ORDER BY rowid LIMIT 1"
                ).fetchone()
                if row is None:
                    return None
                record = CampaignRecord.model_validate_json(row["record"])
                record.status = "running"
                self.write(db, record)
            try:
                if (
                    record.runtime_versions != runtime_versions()
                    or record.method_settings != PREDICTOR_SETTINGS
                    or record.protocol_version != PROTOCOL_VERSION
                ):
                    raise ValueError(
                        "Execution environment or protocol changed; retry with the current environment"
                    )
                snapshot = self.snapshots.get(record.configuration.snapshot_id)
                while True:
                    record.traces = [
                        step_trace(snapshot, t, record.configuration)
                        if t.stop_reason is None
                        else t
                        for t in record.traces
                    ]
                    finished = all(t.stop_reason is not None for t in record.traces)
                    record.status = (
                        "completed"
                        if finished
                        else (
                            "waiting"
                            if record.configuration.mode == "step"
                            else "running"
                        )
                    )
                    with self.store.connect() as db:
                        db.execute("BEGIN IMMEDIATE")
                        status = db.execute(
                            "SELECT status FROM screening_campaigns WHERE id=?",
                            (record.id,),
                        ).fetchone()["status"]
                        if status != "running":
                            return record.id  # cancellation wins if it committed first
                        self.write(db, record)
                    if record.status != "running":
                        break
            except Exception as error:
                with self.store.connect() as db:
                    if (
                        db.execute(
                            "SELECT status FROM screening_campaigns WHERE id=?",
                            (record.id,),
                        ).fetchone()["status"]
                        == "running"
                    ):
                        record.status = "failed"
                        record.error = str(error)
                        self.write(db, record)
            return record.id

    def finalize(self, identity: str) -> CampaignRecord:
        # Lock the immutable protocol before evaluating; scores never return to acquisition.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT record FROM screening_campaigns WHERE id=?", (identity,)
            ).fetchone()
            if row is None:
                raise KeyError("Campaign not found")
            record = CampaignRecord.model_validate_json(row["record"])
            if record.status != "completed":
                raise ValueError(
                    f"Only a completed campaign can be finalized (currently {record.status})"
                )
            if (
                record.protocol_version != PROTOCOL_VERSION
                or record.runtime_versions != runtime_versions()
                or record.method_settings != PREDICTOR_SETTINGS
            ):
                raise ValueError(
                    "Historical protocol or runtime cannot be finalized; create a new campaign"
                )
            record.final_results = final_evaluations(
                self.snapshots.get(record.configuration.snapshot_id),
                record.traces,
                record.configuration,
            )
            differences = []
            for seed in range(
                record.configuration.seed,
                record.configuration.seed + record.configuration.seeds,
            ):
                pair = {
                    r.strategy: r.normalized_auc
                    for r in record.final_results
                    if r.seed == seed
                }
                if pair["uncertainty"] is not None and pair["random"] is not None:
                    differences.append(pair["uncertainty"] - pair["random"])
            record.paired_auc_differences = differences
            record.mean_paired_auc_difference = (
                sum(differences) / len(differences) if differences else None
            )
            record.status = "finalized"
            self.write(db, record)
        return record

    def export(self, identity: str) -> bytes:
        record = self.get(identity)
        snapshot = self.snapshots.get(record.configuration.snapshot_id)
        visible = {
            m.id
            for t in record.traces
            for m in training_matrices(snapshot, t, record.configuration)
        }
        # No full source snapshot is included: it contains acquisition/final oracles.
        observed = {
            d.id: d.model_dump()
            for m in snapshot.matrices
            if m.id in visible
            for d in [*m.doses, *m.single_agents]
        }
        import json

        buffer = io.BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            for name, value in [
                ("campaign.json", record.model_dump()),
                ("observed-responses.json", observed),
                (
                    "provenance.json",
                    {
                        "snapshot_id": snapshot.id,
                        "source_sha256": snapshot.source_sha256,
                        "source_url": snapshot.source_url,
                        "synthetic": snapshot.synthetic,
                        "audit": snapshot.audit,
                        "limitations": snapshot.limitations,
                        "budget_unit": "unique reported response measurements",
                        "predictor": record.method_settings,
                        "runtime": record.runtime_versions,
                        "protocol_version": record.protocol_version,
                        "uncertainty": "ensemble standard deviation; 1.96 SD coverage is descriptive, not a calibrated interval",
                        "final_protocol_locked": record.status == "finalized",
                    },
                ),
            ]:
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.compress_type = ZIP_DEFLATED
                entry.external_attr = 0o100444 << 16
                archive.writestr(
                    entry, json.dumps(value, sort_keys=True, indent=2, allow_nan=False)
                )
        return buffer.getvalue()
