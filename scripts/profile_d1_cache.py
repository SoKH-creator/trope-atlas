"""Profile D1 validation and pair caching using generated data in a temp directory."""

from hashlib import sha256
from pathlib import Path
from platform import platform, python_version
from random import Random
from sqlite3 import sqlite_version
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import SQLiteStore
from trope_atlas.data.permissions import _SYNTHETIC_INPUTS


def profile(root: Path) -> None:
    source = root / "synthetic.csv"
    rng = Random(123)
    lines = ["feature,char_id,work,char_name"]
    for character in range(2400):
        for trope in rng.sample(range(180), 12):
            lines.append(f"T{trope},{character},W{character % 120},C{character}")
    source.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    _SYNTHETIC_INPUTS[source] = (
        "synthetic:d1-profile",
        frozenset({sha256(source.read_bytes()).hexdigest()}),
    )
    store = SQLiteStore(root)
    store.ingest_csvs([source], media=["animated"])
    print(f"{platform()}, Python {python_version()}, SQLite {sqlite_version}")
    print(f"{len(lines) - 1:,} mappings, {source.stat().st_size:,} input bytes")

    def timed(function):
        start = perf_counter()
        result = function()
        return (perf_counter() - start) * 1000, result

    cold_load, analysis = timed(lambda: StoreAnalysis.load(store))
    cold_miss, expected = timed(analysis.frequent_pairs)
    no_cache = StoreAnalysis(
        store, analysis.dataset, analysis.fingerprint, enabled=False
    )
    print(f"First snapshot load {cold_load:.1f} ms; first pair miss {cold_miss:.1f} ms")
    for label, function in (
        ("Load and reconstruct", store.load_snapshot),
        ("Validate existing session", analysis.validate),
        ("Pair hit", analysis.frequent_pairs),
        (
            "Pair miss",
            lambda: (analysis.cache.clear(), timed(analysis.frequent_pairs))[1],
        ),
        ("Pair cache disabled", no_cache.frequent_pairs),
    ):
        if label == "Pair miss":
            samples = [function() for _ in range(9)]
        else:
            samples = [timed(function) for _ in range(9)]
        if label.startswith("Pair"):
            assert all(result == expected for _, result in samples)
        print(f"{label}: {median(ms for ms, _ in samples):.1f} ms (median of 9)")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="trope-atlas-d1-profile-") as directory:
        profile(Path(directory).resolve())
