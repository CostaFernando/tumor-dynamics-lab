"""Public screening interfaces; all generated observations are fictional."""

import csv
from pathlib import Path
import pytest
from tumor_dynamics.storage import Store
from tumor_dynamics.screening_data import import_almanac

FIELDS = [
    "COMBODRUGSEQ",
    "SCREENER",
    "STUDY",
    "TESTDATE",
    "PLATE",
    "PANELNBR",
    "CELLNBR",
    "NSC1",
    "NSC2",
    "CONCINDEX1",
    "CONCINDEX2",
    "CONC1",
    "CONC2",
    "CONCUNIT1",
    "CONCUNIT2",
    "PERCENTGROWTH",
    "VALID",
    "PANEL",
    "CELLNAME",
]


def source_file(path, pairs=20):
    rows = []
    for pair in range(pairs):
        for cell in range(2):
            for dose in range(2):
                rows.append(
                    dict(
                        COMBODRUGSEQ=str(len(rows) + 1),
                        SCREENER="fictional",
                        STUDY=f"study-{pair}-{cell}",
                        TESTDATE="2026-01-01",
                        PLATE="plate",
                        PANELNBR="5",
                        CELLNBR=str(cell),
                        NSC1=str(pair + 1),
                        NSC2="100",
                        CONCINDEX1=str(dose + 1),
                        CONCINDEX2="1",
                        CONC1=str((dose + 1) * 1e-7),
                        CONC2="1e-6",
                        CONCUNIT1="M",
                        CONCUNIT2="M",
                        PERCENTGROWTH=str(120 - pair * 6 - dose * 10 + cell),
                        VALID="Y",
                        PANEL="Fictional breast panel",
                        CELLNAME=f"fictional-{cell}",
                    )
                )
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_import_preserves_source_scale_and_groups_complete_matrices(tmp_path):
    source = source_file(tmp_path / "fictional.csv")
    store = Store(tmp_path / "data")
    snapshot = import_almanac(source, store, synthetic=True)
    assert len(snapshot.matrices) == 40
    assert snapshot.matrices[0].doses[0].response == 120
    assert len(snapshot.matrices[0].doses) == 2
    assert snapshot.source_sha256 and snapshot.synthetic
    assert import_almanac(source, store, synthetic=True).id == snapshot.id
    assert snapshot.audit["excluded_invalid"] == 0


def test_campaign_partitions_pairs_and_only_reveals_selected_measurements(tmp_path):
    from tumor_dynamics.screening import CampaignConfig, CampaignRepository

    store = Store(tmp_path / "data")
    snapshot = import_almanac(
        source_file(tmp_path / "fictional.csv"), store, synthetic=True
    )
    repo = CampaignRepository(store)
    campaign = repo.create(
        CampaignConfig(snapshot_id=snapshot.id, mode="step", rounds=2, seeds=1)
    )
    assert campaign.status == "queued"
    assert campaign.final_results is None
    repo.process_next()
    step = repo.get(campaign.id)
    assert step.status == "waiting"
    trace = step.traces[0]
    groups = [
        set(trace.partitions[k])
        for k in ("initial", "acquisition", "validation", "final")
    ]
    assert [len(g) for g in groups] == [4, 8, 4, 4]
    assert all(not a & b for i, a in enumerate(groups) for b in groups[i + 1 :])
    assert len(trace.points) == 2  # initial prediction and first acquisition
    assert trace.points[-1].acquired_matrices == 1
    assert (
        trace.points[-1].budget == 18
    )  # 4 initial pairs x 2 cells x 2 doses, plus one matrix
    assert not step.final_results
    repo.advance(step.id)
    repo.process_next()
    done = repo.get(step.id)
    assert done.status == "completed"
    locked = repo.finalize(step.id)
    assert locked.status == "finalized"
    assert len(locked.final_results) == 2  # uncertainty and random
    assert locked.final_results[0].points[-1].recall is not None
    with pytest.raises(ValueError, match="finalized"):
        repo.finalize(step.id)


def test_final_responses_cannot_change_exploration_and_export_is_redacted(tmp_path):
    import io, json, zipfile
    from tumor_dynamics.screening import CampaignConfig, CampaignRepository

    source = source_file(tmp_path / "fictional.csv")
    store = Store(tmp_path / "data")
    snapshot = import_almanac(source, store, synthetic=True)
    repo = CampaignRepository(store)
    first = repo.create(CampaignConfig(snapshot_id=snapshot.id, rounds=1, seeds=1))
    final_pairs = set(first.traces[0].partitions["final"])
    with source.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if ":".join(sorted((r["NSC1"], r["NSC2"]))) in final_pairs:
            r["PERCENTGROWTH"] = "-999"
    with source.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    changed = import_almanac(source, store, synthetic=True)
    second = repo.create(
        first.configuration.model_copy(update={"snapshot_id": changed.id})
    )
    repo.process_next()
    repo.process_next()
    a, b = repo.get(first.id), repo.get(second.id)
    assert [(t.points[-1].mae, t.points[-1].recall) for t in a.traces] == [
        (t.points[-1].mae, t.points[-1].recall) for t in b.traces
    ]
    with zipfile.ZipFile(io.BytesIO(repo.export(second.id))) as z:
        assert "-999" not in z.read("observed-responses.json").decode()
        assert json.loads(z.read("campaign.json"))["final_results"] is None
    final = repo.finalize(second.id)
    assert all(r.points[-1].effective_count == 8 for r in final.final_results)


def test_no_effective_panel_reports_undefined_recall_and_cancel_retry_is_distinct(
    tmp_path,
):
    from tumor_dynamics.screening import CampaignConfig, CampaignRepository

    store = Store(tmp_path / "data")
    s = import_almanac(source_file(tmp_path / "fixture.csv"), store, synthetic=True)
    repo = CampaignRepository(store)
    cancelled = repo.create(
        CampaignConfig(snapshot_id=s.id, rounds=1, seeds=1, efficacy_threshold=-1000.0)
    )
    assert repo.cancel(cancelled.id).status == "cancelled"
    retry = repo.retry(cancelled.id)
    assert retry.id != cancelled.id
    repo.process_next()
    final = repo.finalize(retry.id)
    assert all(p.recall is None for r in final.final_results for p in r.points)
    assert all(r.normalized_auc is None for r in final.final_results)
    assert repo.get(cancelled.id).status == "cancelled"


def test_selected_matrix_exposes_its_doses_without_exposing_the_acquisition_pool(
    tmp_path,
):
    from tumor_dynamics.screening import CampaignConfig, CampaignRepository

    store = Store(tmp_path / "data")
    s = import_almanac(source_file(tmp_path / "f.csv"), store, synthetic=True)
    repo = CampaignRepository(store)
    run = repo.create(CampaignConfig(snapshot_id=s.id, seeds=1, rounds=1))
    repo.process_next()
    point = repo.get(run.id).traces[0].points[-1]
    assert len(point.selected_matrices) == 1
    assert len(point.selected_matrices[0].doses) == 2
    assert point.selected_matrices[0].id == point.selected[0]


def test_all_seeds_share_one_final_oracle_and_queued_export_keeps_it_hidden(tmp_path):
    import io, json, zipfile
    from tumor_dynamics.screening import CampaignConfig, CampaignRepository

    store = Store(tmp_path / "data")
    snapshot = import_almanac(source_file(tmp_path / "f.csv"), store, synthetic=True)
    repo = CampaignRepository(store)
    record = repo.create(CampaignConfig(snapshot_id=snapshot.id, seeds=5, rounds=1))
    final = set(record.traces[0].partitions["final"])
    assert all(set(t.partitions["final"]) == final for t in record.traces)
    final_ids = {d.id for m in snapshot.matrices if m.pair in final for d in m.doses}
    with zipfile.ZipFile(io.BytesIO(repo.export(record.id))) as z:
        assert not final_ids & set(json.loads(z.read("observed-responses.json")))
    repo.process_next()
    assert all(
        m.pair not in final
        for t in repo.get(record.id).traces
        for p in t.points
        for m in p.selected_matrices
    )


def test_evidence_keeps_execution_provenance_and_deterministic_archive(tmp_path):
    import io, json, zipfile
    from tumor_dynamics.screening import CampaignConfig, CampaignRepository

    store = Store(tmp_path / "data")
    snapshot = import_almanac(source_file(tmp_path / "f.csv"), store, synthetic=True)
    repo = CampaignRepository(store)
    record = repo.create(CampaignConfig(snapshot_id=snapshot.id, seeds=1, rounds=1))
    assert record.runtime_versions["scikit-learn"]
    with zipfile.ZipFile(io.BytesIO(repo.export(record.id))) as z:
        assert (
            json.loads(z.read("provenance.json"))["runtime"] == record.runtime_versions
        )
        assert all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in z.infolist())
