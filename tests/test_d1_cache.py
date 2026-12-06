import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_d1_metadata import SOURCE, add_alias, grant
from test_d1_store import fixture_csv

from trope_atlas.analysis import AnalysisFilters, analyze_association
from trope_atlas.analysis import store_results as adapters
from trope_atlas.analysis.cache import SnapshotChanged, analysis_key
from trope_atlas.analysis.comparison import summarize_scope, work_scope
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import DataLoadError, SQLiteStore, permissions
from trope_atlas.data import store as store_module
from trope_atlas.data.permissions import _authorize
from trope_atlas.data.search import search_characters
from trope_atlas.visualization.network import build_network


@pytest.fixture
def populated(tmp_path, monkeypatch):
    first = fixture_csv(
        tmp_path,
        monkeypatch,
        "a.csv",
        "Hero,01,Harbor,Míra\nMage,01,Harbor,Míra\nScout,01,Harbor,Míra\n"
        "Hero,02,Harbor,Niko\n",
        source="synthetic:first",
    )
    second = fixture_csv(
        tmp_path,
        monkeypatch,
        "b.csv",
        "Hero,01,Harbor,Ada\nOther,01,Harbor,Ada\n",
        source="synthetic:second",
    )
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([first, second], media=["animated", "animated"])
    return store, first, second


def manifest(cache):
    with closing(sqlite3.connect(cache.path)) as db:
        return db.execute(
            "SELECT cache_kind, params_json, payload_json FROM cache_manifest "
            "JOIN cache_result USING(cache_key) ORDER BY cache_kind"
        ).fetchall()


def workflow(analysis):
    dataset = analysis.dataset
    mira = search_characters(dataset, "Míra").items[0]
    filters = AnalysisFilters(medium="animated", work_keys=(mira.work_key,))
    scope = filters.scope(dataset)
    assert scope == work_scope(dataset, (mira.work_key,))
    assert len(dataset.scope(works=("Harbor",))) == 3
    assert len(dataset.work_titles) == 2
    hero = dataset.trope_ids[mira.source_id, "Hero"]
    mage = dataset.trope_ids[mira.source_id, "Mage"]
    assert len(dataset.trope_display_label(hero)) > len("Hero")
    association = analysis.association(hero, mage, filters=filters)
    comparison = summarize_scope(dataset, hero, mage, scope)
    assert comparison.association == association
    assert association.character_count == 2
    assert association.support == 0.5
    assert comparison.evidence_by_work_key == ((mira.work_key, 1),)
    assert association == analyze_association(dataset, hero, mage, scope=scope)
    pairs = analysis.frequent_pairs(filters=filters)
    assert pairs.character_count == 2
    graph, _ = build_network(pairs, key=dataset.stable_trope_id)
    combos = analysis.expansion((hero, mage), filters=filters)
    assert combos.candidates[0].trope == "Scout"
    assert combos.candidates[0].support == 0.5
    summary = analysis.summary()
    assert (summary.work_count, summary.trope_count, summary.report.mapping_count) == (
        2,
        5,
        6,
    )
    assert [row.mapping_count for row in summary.by_source] == [4, 2]
    return (
        summary,
        association,
        pairs,
        combos,
        analysis.positions(graph, filters=filters),
    )


def test_synthetic_end_to_end_hit_miss_no_cache(populated, monkeypatch):
    store, _, _ = populated
    cold = StoreAnalysis.load(store)
    disabled = StoreAnalysis.load(store, enabled=False)
    expected = workflow(disabled)
    assert not cold.cache.path.exists()
    assert workflow(cold) == expected
    entries = manifest(cold.cache)
    assert len(entries) == 5
    for kind, _, payload in entries:
        rows = json.loads(payload)
        if kind == "network_layout":
            assert all(len(xy) == 2 for xy in rows.values())
        if kind == "trope_pair_counts":
            assert all(pair["trope_a"] < pair["trope_b"] for pair in rows["pairs"])
            assert all(
                pair["trope_a"] in cold.dataset.trope_id_to_characters
                for pair in rows["pairs"]
            )

    def unexpected(*args, **kwargs):
        pytest.fail("warm lookup recomputed")

    with monkeypatch.context() as patch:
        patch.setattr(cold.cache, "_write", unexpected)
        assert workflow(cold) == expected

    # Canonical set order and duplicates are irrelevant, while explicit empty
    # selection has a different population from unrestricted selection.
    keys = tuple(cold.dataset.work_titles)
    a = cold.frequent_pairs(filters=AnalysisFilters(work_keys=keys))
    b = cold.frequent_pairs(
        filters=AnalysisFilters(work_keys=(*reversed(keys), keys[0]))
    )
    assert a == b
    assert len(manifest(cold.cache)) == 6
    assert (
        cold.frequent_pairs(filters=AnalysisFilters(work_keys=())).character_count == 0
    )
    assert cold.frequent_pairs().character_count == 3
    assert len(manifest(cold.cache)) == 8


@pytest.mark.parametrize("change", ["payload", "schema_version", "duplicate", "file"])
def test_cache_failure_falls_back(populated, change, monkeypatch):
    store, _, _ = populated
    analysis = StoreAnalysis.load(store)
    expected = analysis.summary()
    if change == "file":
        analysis.cache.path.write_bytes(b"bad sqlite")
    else:
        with closing(sqlite3.connect(analysis.cache.path)) as db, db:
            if change == "payload":
                db.execute("UPDATE cache_result SET payload_json = x'00'")
            elif change == "schema_version":
                db.execute(
                    "UPDATE cache_manifest SET output_schema_version = 'unsupported'"
                )
            else:
                db.execute("ALTER TABLE cache_result RENAME TO replacement")
                db.execute("CREATE TABLE cache_result AS SELECT * FROM replacement")
                db.execute("INSERT INTO cache_result SELECT * FROM replacement")
    calls = []
    original = adapters.summarize_dataset
    implementation = adapters._implementation

    def recompute(dataset):
        calls.append(dataset)
        return original(dataset)

    monkeypatch.setattr(adapters, "summarize_dataset", recompute)
    monkeypatch.setattr(
        adapters,
        "_implementation",
        lambda function: implementation(
            original if function is recompute else function
        ),
    )
    assert analysis.summary() == expected
    assert calls == [analysis.dataset]


@pytest.mark.parametrize("change", ["snapshot", "rights"])
def test_change_during_miss_cannot_publish(populated, monkeypatch, change):
    store, source, _ = populated
    analysis = StoreAnalysis.load(store)
    original = adapters.summarize_dataset

    def compute(dataset):
        if change == "snapshot":
            fixture_csv(
                tmp_path=source.parent,
                monkeypatch=monkeypatch,
                name=source.name,
                rows="Guide,09,Harbor,June\n",
                source="synthetic:first",
            )
            store.ingest_csvs([source], media=["animated"])
        else:
            monkeypatch.delitem(permissions._SYNTHETIC_INPUTS, source)
        return original(dataset)

    monkeypatch.setattr(adapters, "summarize_dataset", compute)
    error = (
        "STORE_SNAPSHOT_CHANGED"
        if change == "snapshot"
        else "SOURCE_PERMISSION_BLOCKED"
    )
    with pytest.raises(DataLoadError, match=error):
        analysis.summary()
    assert not analysis.cache.path.exists()


@pytest.mark.parametrize(
    "change", ["revoked", "condition", "scope", "evidence", "integrity"]
)
def test_gate_precedes_cache_and_session(populated, monkeypatch, change):
    store, first, _ = populated
    analysis = StoreAnalysis.load(store)
    analysis.summary()
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(store.directory.parent))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run()
    app.radio[0].set_value("로컬 SQLite").run()
    app.button[0].click().run()
    assert app.metric and not app.exception

    grant = _authorize(first, permissions.LOCAL_ANALYSIS)
    if change == "revoked":
        monkeypatch.delitem(permissions._SYNTHETIC_INPUTS, first)
    elif change == "integrity":
        with closing(sqlite3.connect(store.path)) as db, db:
            db.execute("UPDATE character SET source_name = 'changed'")
    else:
        updates = {
            "condition": {"condition": "changed"},
            "scope": {"operations": (*grant.operations, ("new_operation", "allowed"))},
            "evidence": {"evidence": "changed"},
        }
        monkeypatch.setitem(
            permissions._REVIEWED_GRANTS, first, replace(grant, **updates[change])
        )

    def unexpected(*args, **kwargs):
        pytest.fail("blocked cache lookup touched the cache")

    monkeypatch.setattr(analysis.cache, "_read", unexpected)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        analysis.summary()
    app.run()
    assert not app.metric
    assert "SOURCE_PERMISSION_BLOCKED" in app.error[0].value
    bytes_before = store.path.read_bytes()
    analysis.cache.clear()
    assert not manifest(analysis.cache)
    assert store.path.read_bytes() == bytes_before
    assert first.exists()


def test_metadata_review_and_revocation_invalidate(populated, monkeypatch):
    store, _, _ = populated
    repo = store.metadata
    grant(monkeypatch, SOURCE)
    repo.register_source(SOURCE)
    subject = search_characters(store.load(), "Míra").items[0].internal_id
    label, proofs = add_alias(repo, subject, "새 이름")
    repo.review("label", label, "reviewed", "reader", evidence_ids=proofs)
    reviewed = StoreAnalysis.load(store)
    reviewed.summary()
    assert repo.search("character", "새 이름")
    repo.withdraw_review("label", label, "reader")
    assert store.fingerprint() != reviewed.fingerprint
    with pytest.raises(SnapshotChanged):
        reviewed.summary()
    assert not repo.search("character", "새 이름")

    from trope_atlas.data.metadata_policy import _REVIEWED_METADATA_GRANTS

    current = StoreAnalysis.load(store)
    monkeypatch.delitem(_REVIEWED_METADATA_GRANTS, SOURCE)
    assert store.fingerprint() != current.fingerprint
    with pytest.raises(SnapshotChanged):
        current.summary()


def test_fingerprint_and_key_versions(populated, monkeypatch):
    store, first, second = populated
    original = store.fingerprint()
    store.ingest_csvs([second, first], media=["animated", "animated"])
    assert store.fingerprint() == original
    for name in ("NORMALIZER_VERSION", "TRANSFORM_VERSION", "METADATA_POLICY_VERSION"):
        with monkeypatch.context() as patch:
            patch.setattr(store_module, name, "different")
            assert store.fingerprint() != original
    with store._read_transaction() as (db, key, _):
        records, grants = store._validate_active(db, key)
        with monkeypatch.context() as patch:
            patch.setattr(store_module, "SCHEMA_VERSION", 99)
            assert store._fingerprint(db, records, grants) != original
    with monkeypatch.context() as patch:
        patch.setattr(permissions, "POLICY_VERSION", "different")
        # Legacy approvals and their seals remain valid under the new local policy.
        assert store.fingerprint() != original
        store.ingest_csvs([first, second], media=["animated", "animated"])
        assert store.fingerprint() != original
    args = dict(
        api="defined by code",
        algorithm="implemented",
        output="schema",
        seed=7,
        params={"limit": 1, "scope": None},
    )
    key = analysis_key(original, "network_layout", **args)
    assert (
        analysis_key(
            original,
            "network_layout",
            **(args | {"params": {"scope": None, "limit": 1}}),
        )
        == key
    )
    for field, value in (
        ("api", "new"),
        ("output", "new"),
        ("algorithm", "new"),
        ("seed", 8),
        ("params", {"scope": [], "limit": 1}),
    ):
        assert (
            analysis_key(original, "network_layout", **(args | {field: value})) != key
        )
    with pytest.raises(ValueError):
        analysis_key(
            original, "network_layout", **(args | {"params": {"limit": float("nan")}})
        )


def test_empty_and_no_authority(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path)
    empty = fixture_csv(tmp_path, monkeypatch, "empty.csv", "")
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.ingest_csvs([tmp_path / "unregistered.csv"])
    assert not store.path.exists()
    store.ingest_csvs([empty])
    result = StoreAnalysis.load(store)
    assert result.summary().report.character_count == 0
    assert result.frequent_pairs().pairs == ()
    assert result.summary() == StoreAnalysis.load(store, enabled=False).summary()


def test_cache_clear_refuses_foreign_sqlite(populated):
    store, _, _ = populated
    analysis = StoreAnalysis.load(store)
    with closing(sqlite3.connect(analysis.cache.path)) as db, db:
        db.execute("CREATE TABLE foreign_data (value TEXT)")
        db.execute("INSERT INTO foreign_data VALUES ('preserve')")
    content = analysis.cache.path.read_bytes()
    with pytest.raises(ValueError, match="Unrecognized analysis cache"):
        analysis.cache.clear()
    assert analysis.cache.path.read_bytes() == content
    assert analysis.summary().work_count == 2


def test_layout_seed_and_version_miss(populated, monkeypatch):
    store, _, _ = populated
    result = StoreAnalysis.load(store)
    graph, _ = build_network(
        result.frequent_pairs(), key=result.dataset.stable_trope_id
    )
    default = result.positions(graph)
    assert result.positions(graph) == default
    assert result.positions(graph, seed=19) != default
    rows = manifest(result.cache)
    assert sum(kind == "network_layout" for kind, _, _ in rows) == 2
    implementation = adapters._implementation
    monkeypatch.setattr(
        adapters,
        "_implementation",
        lambda function: (
            implementation(function)
            if function is not adapters.layout_positions
            else "changed layout implementation"
        ),
    )
    assert result.positions(graph) == default
    assert sum(kind == "network_layout" for kind, _, _ in manifest(result.cache)) == 3


@pytest.mark.parametrize("journal", ["delete", "wal"])
def test_reused_snapshot_rechecks_changes_in_another_session(
    populated, monkeypatch, journal
):
    store, _, _ = populated
    peer = SQLiteStore(store.directory.parent)
    calls = 0
    digest = store_module._digest

    def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return digest(*args, **kwargs)

    monkeypatch.setattr(store_module, "_digest", counted)
    with closing(sqlite3.connect(store.path)) as writer:
        assert writer.execute(f"PRAGMA journal_mode={journal}").fetchone() == (journal,)
        analysis = StoreAnalysis.load(store)
        other = StoreAnalysis.load(peer)
        assert calls == 2
        for current in (analysis, other):
            current.validate()
            assert current.summary().report.character_count == 3
            assert current.cache.store.load_snapshot()[0] is current.dataset
        assert calls == 2
        assert store.verify() == analysis.fingerprint
        assert calls == 3

        # Retain the writer connection so WAL changes are seen before checkpoint.
        with writer:
            writer.execute("UPDATE character SET source_name='Edited'")
        for current in (analysis, other):
            with pytest.raises(DataLoadError, match="store integrity"):
                current.summary()
        assert calls == 5
