import sqlite3
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.analysis.dashboard import MediumSummary, summarize_dataset
from trope_atlas.data import (
    DataLoadError,
    SQLiteStore,
    load_aloha_zip,
    load_csv,
    load_csvs,
    permissions,
)
from trope_atlas.data.__main__ import main
from trope_atlas.data.permissions import Grant
from trope_atlas.data.store import _Batch
from trope_atlas.ui import home

HEADER = "feature,char_id,work,char_name\n"
APP = Path(__file__).resolve().parents[1] / "app.py"


def fixture_csv(tmp_path, monkeypatch, name, rows, *, source="synthetic:store"):
    path = tmp_path / name
    path.write_bytes((HEADER + rows).encode())
    register_synthetic(monkeypatch, path, source_id=source)
    return path


def test_round_trip_provenance_and_idempotence(tmp_path, monkeypatch):
    source = fixture_csv(
        tmp_path,
        monkeypatch,
        "test.csv",
        "Hero,001, Ｇlass   Harbor ,Élan\nHero,001, Ｇlass   Harbor ,Élan\n",
    )
    expected = load_csv(source)
    store = SQLiteStore(tmp_path)
    (first,) = store.ingest_csvs([source])
    fingerprint = store.fingerprint()
    (second,) = store.ingest_csvs([source])
    assert first != second
    assert store.fingerprint() == fingerprint
    actual = SQLiteStore(tmp_path).load()
    assert actual.characters == expected.characters
    assert actual.work_titles == expected.work_titles
    assert actual.trope_ids == expected.trope_ids
    assert actual.character_to_tropes == expected.character_to_tropes
    assert actual.report.raw_rows == 2
    assert actual.report.mapping_count == 1
    assert actual.report.duplicate_rows == 1

    with store._transaction() as (db, _):
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("PRAGMA foreign_keys").fetchone() == (1,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute(
            "SELECT sha256, size_bytes, relative_path FROM source_file"
        ).fetchall() == [
            (sha256(source.read_bytes()).hexdigest(), source.stat().st_size, "test.csv")
        ]
        assert db.execute(
            "SELECT title_search_key, created_ingest_id FROM work"
        ).fetchone() == ("glass harbor", first)
        assert db.execute("SELECT first_seen_row FROM mapping_evidence").fetchall() == [
            (2,)
        ]
        assert db.execute("SELECT ingest_id FROM active_snapshot").fetchone() == (
            second,
        )
        assert (
            db.execute(
                "SELECT rows_read, rows_accepted, duplicate_mappings, rejected_rows FROM ingest_run"
            ).fetchall()
            == [(2, 1, 1, 0)] * 2
        )


def test_multiple_source_dashboard_uses_ids_and_preserves_legacy_labels(
    tmp_path, monkeypatch
):
    animated_a = fixture_csv(
        tmp_path, monkeypatch, "a.csv", "Hero,01,Shared,Ada\n", source="synthetic:a"
    )
    animated_b = fixture_csv(
        tmp_path, monkeypatch, "b.csv", "Hero,01,Shared,Ben\n", source="synthetic:b"
    )
    live_a = fixture_csv(
        tmp_path, monkeypatch, "live.csv", "Hero,02,Shared,Cal\n", source="synthetic:a"
    )
    inputs, media = [animated_a, animated_b, live_a], ["animated", "animated", "live"]
    store = SQLiteStore(tmp_path)
    store.ingest_csvs(inputs, media=media)
    dataset = store.load()
    summary = summarize_dataset(dataset)
    assert (summary.work_count, summary.trope_count, summary.report.mapping_count) == (
        3,
        2,
        3,
    )
    assert (summary.report.work_count, summary.report.trope_count) == (1, 1)
    assert summary.by_medium == (
        MediumSummary("animated", 2, 2, 2, 2, 2),
        MediumSummary("live", 1, 1, 1, 1, 1),
    )
    assert dataset.scope(works=["Shared"]) == frozenset(dataset.characters)
    assert dataset.characters == load_csvs(inputs, media=media).characters
    assert all(
        len(postings) == 1 for postings in dataset.work_key_to_characters.values()
    )


def test_replacement_removes_old_only_and_bad_row_preserves_active(
    tmp_path, monkeypatch
):
    old = fixture_csv(
        tmp_path, monkeypatch, "old.csv", "Gone,1,Work,Ada\nKeep,1,Work,Ada\n"
    )
    new = fixture_csv(tmp_path, monkeypatch, "new.csv", "Keep,1,Work,Ada\n")
    malformed = fixture_csv(
        tmp_path, monkeypatch, "bad.csv", "Keep,1,Work,Ada\nmissing,field\n"
    )
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([old])
    initial = store.load()
    old_fingerprint = store.fingerprint()
    with pytest.raises(DataLoadError, match="CSV_ROW_WIDTH_INVALID"):
        store.ingest_csvs([malformed])
    assert store.load() == initial
    assert store.fingerprint() == old_fingerprint
    with store._transaction() as (db, _):
        assert db.execute(
            "SELECT rejected_rows, error_code, json_extract(report_json, '$.row') FROM ingest_run WHERE status='failed'"
        ).fetchone() == (1, "CSV_ROW_WIDTH_INVALID", 3)
    store.ingest_csvs([new])
    actual = store.load()
    assert actual.character_to_tropes == {"1": frozenset({"Keep"})}
    assert actual.characters["1"].internal_id == initial.characters["1"].internal_id
    assert store.fingerprint() != old_fingerprint


@pytest.mark.parametrize(
    ("violation", "error_code"),
    [
        (
            "INSERT INTO character_trope VALUES ('missing_character', 'missing_trope')",
            "INVALID_FOREIGN_KEY",
        ),
        (
            "INSERT INTO character_trope SELECT * FROM character_trope LIMIT 1",
            "STORE_SQLITE_ERROR",
        ),
    ],
)
def test_sql_violation_rolls_back_whole_batch(
    tmp_path, monkeypatch, violation, error_code
):
    old = fixture_csv(
        tmp_path, monkeypatch, "old.csv", "Old,1,Work,Ada\n", source="synthetic:a"
    )
    new = fixture_csv(
        tmp_path, monkeypatch, "new.csv", "New,1,Work,Ada\n", source="synthetic:a"
    )
    other = fixture_csv(
        tmp_path, monkeypatch, "other.csv", "Other,2,Work,Ben\n", source="synthetic:z"
    )
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([old])
    original = store.load()
    write = _Batch.write

    def fail_after_write(batch, db):
        write(batch, db)
        if batch.source_id == "synthetic:z":
            db.execute(violation)

    monkeypatch.setattr(_Batch, "write", fail_after_write)
    with pytest.raises(DataLoadError, match=error_code):
        store.ingest_csvs([new, other])
    assert store.load() == original
    with store._transaction() as (db, _):
        assert db.execute("SELECT count(*) FROM source_file").fetchone() == (1,)
        assert db.execute(
            "SELECT count(*) FROM ingest_run WHERE status='failed'"
        ).fetchone() == (2,)


@pytest.mark.parametrize("status", ["unknown", "pending", "prohibited"])
def test_denied_status_blocks_loader_zip_and_ingest_before_read(
    tmp_path, monkeypatch, status
):
    path = tmp_path / "synthetic.csv"
    grant = Grant(
        path,
        "synthetic:fake",
        frozenset({"0" * 64}),
        status,
        "claimed",
        tuple((op, "allowed") for op in permissions.LOCAL_ANALYSIS),
    )
    monkeypatch.setitem(permissions._REVIEWED_GRANTS, path, grant)

    def forbidden(*args, **kwargs):
        pytest.fail("unapproved file was opened")

    monkeypatch.setattr(Path, "open", forbidden)
    for load in (
        load_csv,
        load_aloha_zip,
        lambda p: SQLiteStore(tmp_path).ingest_csvs([p]),
    ):
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            load(path)


def test_unregistered_csv_and_cli_cannot_self_declare_synthetic(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "synthetic.csv"
    path.write_text(HEADER + "Hero,1,Example,Ada\n", encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv", ["data", "--data-dir", str(tmp_path), "ingest", str(path)]
    )
    with pytest.raises(SystemExit, match="1"):
        main()
    assert "SOURCE_PERMISSION_BLOCKED" in capsys.readouterr().err
    assert not (tmp_path / "store").exists()
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        load_csv(path)


def test_restricted_scope_hash_and_schema(tmp_path, monkeypatch):
    path = fixture_csv(tmp_path, monkeypatch, "test.csv", "Hero,1,Work,Ada\n")
    approved = permissions._authorize(path, permissions.LOCAL_ANALYSIS)
    grant = replace(approved, status="restricted", operations=approved.operations[:-3])
    monkeypatch.setitem(permissions._REVIEWED_GRANTS, path, grant)
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([path])
    assert store.load().report.mapping_count == 1
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        permissions._authorize(path, ("redistribute",))
    monkeypatch.setitem(permissions._REVIEWED_GRANTS, path, replace(grant, evidence=""))
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.load()
    monkeypatch.setitem(
        permissions._REVIEWED_GRANTS, path, replace(grant, schema_version="9")
    )
    with pytest.raises(DataLoadError, match="SOURCE_SCHEMA_UNSUPPORTED"):
        load_csv(path)
    monkeypatch.setitem(permissions._REVIEWED_GRANTS, path, grant)
    path.write_bytes(path.read_bytes().replace(b"Hero", b"Villain"))
    with pytest.raises(DataLoadError, match="SOURCE_FILE_HASH_MISMATCH"):
        store.ingest_csvs([path])


def test_store_rejects_existing_unapproved_db_even_with_forged_labels(
    tmp_path, monkeypatch
):
    store = SQLiteStore(tmp_path)
    store.directory.mkdir()
    with closing(sqlite3.connect(store.path)) as db:
        db.execute("CREATE TABLE legacy (payload TEXT)")
    original = sqlite3.connect

    def unexpected_connect(*args, **kwargs):
        pytest.fail("unapproved legacy database was opened")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", unexpected_connect)
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            store.load()

    # Use a separate, valid store and simulate a modified database with plausible provenance.
    source = fixture_csv(tmp_path, monkeypatch, "test.csv", "Hero,1,Work,Ada\n")
    genuine = SQLiteStore(tmp_path / "genuine")
    genuine.ingest_csvs([source])
    with closing(original(genuine.path)) as db, db:
        db.execute("UPDATE character SET source_name = 'Injected'")
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        genuine.load()


def test_zip_archive_and_member_limits_are_separate(tmp_path, monkeypatch):
    member = (HEADER + "Hero,1,Work,Ada\n").encode()
    path = tmp_path / "fixture.zip"
    from zipfile import ZIP_DEFLATED

    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("pack/char_features_animated.csv", member)
        z.writestr("pack/ignored.txt", b"decorative member")
    register_synthetic(monkeypatch, path)
    zip_size = path.stat().st_size
    assert zip_size > len(member)
    args = {
        "media": ("animated",),
        "max_zip_bytes": zip_size,
        "max_csv_bytes": len(member),
    }
    assert load_aloha_zip(path, **args).report.mapping_count == 1
    with pytest.raises(DataLoadError, match="ZIP size"):
        load_aloha_zip(path, **(args | {"max_zip_bytes": zip_size - 1}))
    with pytest.raises(DataLoadError, match="CSV size"):
        load_aloha_zip(path, **(args | {"max_csv_bytes": len(member) - 1}))


def test_zip_rejects_traversal_even_in_unselected_entry(tmp_path, monkeypatch):
    path = tmp_path / "fixture.zip"
    with ZipFile(path, "w") as z:
        z.writestr("char_features_animated.csv", HEADER + "Hero,1,Work,Ada\n")
        z.writestr("..\\unsafe.txt", "synthetic")
    register_synthetic(monkeypatch, path)
    with pytest.raises(DataLoadError, match="ZIP_PATH_INVALID"):
        load_aloha_zip(path, media=("animated",))


def test_app_sqlite_and_permission_revocation(tmp_path, monkeypatch):
    source = fixture_csv(tmp_path, monkeypatch, "test.csv", "Hero,1,Work,Ada\n")
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([source])
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(str(APP)).run()
    app.radio[0].set_value("로컬 SQLite").run()
    app.button[0].click().run()
    assert not app.exception
    assert {metric.label: metric.value for metric in app.metric}["고유 작품"] == "1"
    monkeypatch.delitem(permissions._SYNTHETIC_INPUTS, source)
    app.run()
    assert not app.metric
    assert "SOURCE_PERMISSION_BLOCKED" in app.error[0].value


def test_app_rejects_prior_session_value(tmp_path, monkeypatch):
    source = fixture_csv(tmp_path, monkeypatch, "test.csv", "Hero,1,Work,Ada\n")
    legacy = load_csv(source)
    app = AppTest.from_file(str(APP)).run()
    app.session_state[home._DATASET] = legacy
    app.session_state[home._SUMMARY] = summarize_dataset(legacy)
    app.run()
    assert not app.metric
    assert "SOURCE_PERMISSION_BLOCKED" in app.error[0].value
