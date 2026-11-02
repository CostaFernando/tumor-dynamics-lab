"""Explicitly fictional, deterministic screening demonstration."""

import csv
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from .screening_data import import_almanac
from .storage import Store


def setup_screening_demo(store: Store):
    fields = [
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
    ]
    with TemporaryDirectory() as folder:
        path = Path(folder) / "fictional.csv"
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            identity = 0
            for a, b in combinations(range(1, 13), 2):
                for cell in range(2):
                    for dose in range(1, 4):
                        identity += 1
                        writer.writerow(
                            dict(
                                COMBODRUGSEQ=identity,
                                SCREENER="FICTIONAL",
                                STUDY=f"fictional-{a}-{b}-{cell}",
                                PLATE="fictional",
                                CELLNAME=f"Fictional cell {cell + 1}",
                                NSC1=a,
                                NSC2=b,
                                CONC1=dose * 1e-7,
                                CONC2=1e-6,
                                CONCUNIT1="M",
                                CONCUNIT2="M",
                                CONCINDEX1=dose,
                                CONCINDEX2=1,
                                PERCENTGROWTH=120
                                - ((a * 7 + b * 3) % 70)
                                - dose * 12
                                + cell * 4,
                                VALID="Y",
                            )
                        )
        return import_almanac(path, store, synthetic=True)
