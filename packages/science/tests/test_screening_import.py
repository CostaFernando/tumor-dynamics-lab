import csv
from test_screening import source_file, FIELDS
from tumor_dynamics.storage import Store
from tumor_dynamics.screening_data import import_almanac


def test_import_filters_declared_drug_panel_and_canonicalizes_doses(tmp_path):
    path = source_file(tmp_path / "fixture.csv")
    with path.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["NSC1"], r["NSC2"] = r["NSC2"], r["NSC1"]
        r["CONC1"], r["CONC2"] = r["CONC2"], r["CONC1"]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    data = import_almanac(
        path,
        Store(tmp_path / "data"),
        drugs=["1", "2", "3", "4", "5", "100"],
        synthetic=True,
    )
    assert len(data.matrices) == 10
    dose = data.matrices[0].doses[0]
    assert (dose.drug_a, dose.drug_b, dose.dose_a, dose.dose_b) == (
        "1",
        "100",
        1e-7,
        1e-6,
    )


def test_repeated_plates_in_same_source_experiment_are_acquired_together(tmp_path):
    path = source_file(tmp_path / "fixture.csv")
    with path.open() as f:
        rows = list(csv.DictReader(f))
    repeat = dict(rows[0], COMBODRUGSEQ="repeated-well-mean", PLATE="repeat-plate")
    with path.open("a", newline="") as f:
        csv.DictWriter(f, fieldnames=FIELDS).writerow(repeat)
    data = import_almanac(path, Store(tmp_path / "data"), synthetic=True)
    matching = [
        m for m in data.matrices if m.pair == "1:100" and m.cell == "fictional-0"
    ]
    assert len(matching) == 1 and len(matching[0].doses) == 3


def test_import_retains_single_agents_with_blank_inactive_fields(tmp_path):
    path = source_file(tmp_path / "fixture.csv")
    with path.open() as f:
        rows = list(csv.DictReader(f))
    mono = dict(
        rows[0],
        COMBODRUGSEQ="single-agent",
        NSC2="",
        CONCINDEX2="0",
        CONC2="",
        CONCUNIT2="",
        PERCENTGROWTH="80",
    )
    with path.open("a", newline="") as f:
        csv.DictWriter(f, fieldnames=FIELDS).writerow(mono)
    data = import_almanac(path, Store(tmp_path / "data"), synthetic=True)
    matrix = next(
        m for m in data.matrices if m.pair == "1:100" and m.cell == "fictional-0"
    )
    assert data.audit["excluded_malformed"] == 0
    assert len(matrix.single_agents) == 1 and matrix.single_agents[0].response == 80
