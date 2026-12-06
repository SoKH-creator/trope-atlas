import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from app_actions import load, search
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.data import DataLoadError, SQLiteStore, permissions
from trope_atlas.data.adapters import (
    LinkObservation,
    LinkTarget,
    candidates,
    stage_identifier,
)
from trope_atlas.data.metadata import review_subject
from trope_atlas.data.metadata_policy import (
    _REVIEWED_METADATA_GRANTS,
    LOCAL_METADATA,
    MetadataGrant,
)
from trope_atlas.data.permissions import _authorize
from trope_atlas.data.store import _Batch, _now
from trope_atlas.data.store_schema import MIGRATIONS

SOURCE = "synthetic:metadata"
OTHER = "synthetic:official"
CORE = "synthetic:core"
HEADER = "feature,char_id,work,char_name\n"
FIELDS = (
    "localized_label",
    "work_start_year",
    "edition_kind",
    "work_identifier",
    "evidence",
    "aloha_mapping",
    "gala_definition",
    "gala_film_tv",
    "tvtropes2imdb",
    "imdb_basics",
    "imdb_akas",
    "anime_offline_db",
)


def csv(tmp_path, monkeypatch, name, rows, source_id=CORE):
    path = tmp_path / f"{name}.csv"
    path.write_text(HEADER + rows, encoding="utf-8")
    register_synthetic(monkeypatch, path, source_id=source_id)
    return path


def grant(monkeypatch, source, *, operations=LOCAL_METADATA, fields=FIELDS):
    registered = MetadataGrant(
        source,
        "synthetic",
        "directly authored in this test",
        operations,
        fields,
        "fixture-v1",
    )
    monkeypatch.setitem(_REVIEWED_METADATA_GRANTS, source, registered)
    return registered


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = csv(
        tmp_path,
        monkeypatch,
        "core",
        "Shared,1,Hollow Peak,Mira\nSolo,2,Blue Vale,Niko\n",
    )
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([path], media=["animated"])
    for source in (SOURCE, OTHER):
        grant(monkeypatch, source)
        store.metadata.register_source(source)
    return store, path


def character_id(store, name="Mira"):
    return next(
        c.internal_id for c in store.load().characters.values() if c.char_name == name
    )


def add_alias(repo, entity_id, text, *, sources=(SOURCE,), label_kind="alias"):
    label = repo.propose_label("character", entity_id, "ko", text, label_kind, SOURCE)
    subject = review_subject(
        "label",
        entity_kind="character",
        entity_id=entity_id,
        language="ko",
        label_text=text,
        label_kind=label_kind,
    )
    proofs = tuple(
        repo.add_evidence(
            source,
            "official_name" if label_kind == "display" else "alias",
            f"fixture/{label}/{index}",
            subject,
            edition_scope="series",
        )
        for index, source in enumerate(sources)
    )
    return label, proofs


def identifier(
    repo, work, external_id="f-3", *, source=SOURCE, edition="series", conflict=False
):
    result = repo.propose_identifier(
        work,
        "fixture",
        external_id,
        source,
        candidate_method="exact",
        edition_scope=edition,
        conflict=conflict,
        confidence_tier="high",
    )
    subject = review_subject(
        "identifier",
        work_id=work,
        namespace="fixture",
        external_id=external_id,
        edition_scope=edition,
    )
    proof = repo.add_evidence(OTHER, "direct", result, subject, edition_scope=edition)
    return result, proof


def years(repo, work, year, *, edition="series"):
    record = repo.propose_metadata(
        work, "work_start_year", year, SOURCE, edition_scope=edition
    )
    subject = review_subject(
        "metadata",
        work_id=work,
        field_name="work_start_year",
        value_text=year,
        edition_scope=edition,
    )
    proof = repo.add_evidence(OTHER, "direct", record, subject, edition_scope=edition)
    return record, proof


def test_reviewed_search_pagination_and_permission_revocation(database, monkeypatch):
    store, _ = database
    repo = store.metadata
    first, second = character_id(store), character_id(store, "Niko")
    one, proofs = add_alias(repo, first, "별   항해자 Ａ", sources=(SOURCE, OTHER))
    two, other = add_alias(repo, second, "별 항해자 A")
    assert not repo.search("character", "별 항해자 a")
    with pytest.raises(ValueError, match="requires evidence"):
        repo.review("label", one, "reviewed", "reader")
    with pytest.raises(ValueError, match="same entity"):
        repo.review("label", one, "reviewed", "reader", evidence_ids=other)
    with pytest.raises(ValueError, match="decision and reviewer"):
        repo.review("label", one, "reviewed", " ", evidence_ids=proofs)
    before = repo.digests()
    repo.review("label", one, "reviewed", "reader", evidence_ids=proofs)
    repo.review("label", two, "reviewed", "reader", evidence_ids=other)
    expected = tuple(
        match for match in repo.name_matches("character", "별") if match.label_id
    )
    assert repo.reviewed_name_matches(("character", "work", "trope"), "별") == {
        "character": expected,
        "work": (),
        "trope": (),
    }
    after = repo.digests()
    assert before[0] != after[0] and before[1] == after[1]
    assert after == repo.digests()
    page = repo.search_page("character", " 별  항해자 a ", limit=1)
    assert page.total == 2
    assert [
        page.items[0].entity_id,
        repo.search("character", "별 항해자 a", offset=1)[0].entity_id,
    ] == sorted([first, second])
    assert repo.search("character", "ｍｉｒａ")[0].original == "Mira"
    assert repo.character_alias(first)[0]["evidence_ids"] == tuple(sorted(proofs))
    assert repo.evidence(proofs[1])["source_id"] == OTHER
    monkeypatch.setitem(
        _REVIEWED_METADATA_GRANTS,
        OTHER,
        replace(_REVIEWED_METADATA_GRANTS[OTHER], status="prohibited"),
    )
    assert repo.digests()[1] != after[1]
    assert repo.search("character", "별 항해자 a")[0].entity_id == second
    assert not repo.character_alias(first)
    assert character_id(store) == first


def test_reviewed_years_and_identifiers_keep_conflicts_and_proofs(database):
    store, _ = database
    repo = store.metadata
    work = store.load().resolve_work("Hollow Peak").work_id
    second = store.load().resolve_work("Blue Vale").work_id
    year, proof = years(repo, work, "2040")
    candidate, external_proof = identifier(repo, work)
    assert not repo.verified_metadata(work)
    assert not repo.verified_identifiers(work)
    mismatched = repo.add_evidence(
        OTHER,
        "direct",
        "mismatched",
        repo.evidence(external_proof)["subject_key"],
        edition_scope="feature",
    )
    with pytest.raises(ValueError, match="same edition"):
        repo.review(
            "identifier", candidate, "accepted", "reader", evidence_ids=(mismatched,)
        )
    repo.review(
        "identifier", candidate, "accepted", "reader", evidence_ids=(external_proof,)
    )
    repo.review("metadata", year, "verified", "reader", evidence_ids=(proof,))
    assert repo.verified_identifiers(work)[0]["external_id"] == "f-3"
    assert repo.verified_metadata(work)[0]["value_text"] == "2040"
    assert repo.verified_start_year(work) == 2040
    duplicate, second_proof = identifier(repo, work, source=OTHER)
    repo.review(
        "identifier", duplicate, "accepted", "reader", evidence_ids=(second_proof,)
    )
    assert set(repo.verified_identifiers(work)[0]["evidence_ids"]) == {
        external_proof,
        second_proof,
    }
    disputed, dispute_proof = identifier(repo, second)
    repo.review(
        "identifier", disputed, "accepted", "reader", evidence_ids=(dispute_proof,)
    )
    assert not repo.verified_identifiers(work)
    assert not repo.verified_identifiers(second)
    assert len(repo.review_records("identifier", work)) == 2
    alternate, alternate_proof = years(repo, work, "2041", edition="feature")
    repo.review(
        "metadata", alternate, "verified", "reader", evidence_ids=(alternate_proof,)
    )
    assert not repo.verified_metadata(work)
    assert len(repo.review_records("metadata", work)) == 2
    rejected, _ = years(repo, work, "2042")
    repo.review("metadata", rejected, "rejected", "reader")
    assert any(
        row["verification_status"] == "rejected"
        for row in repo.review_records("metadata", work)
    )
    assert store.load().resolve_work("Hollow Peak").work_id == work
    assert store.load().resolve_work("Blue Vale").work_id == second


def test_edition_review_rechecks_existing_year_and_identifier(database):
    store, _ = database
    repo = store.metadata
    work = store.load().resolve_work("Hollow Peak").work_id
    year, proof = years(repo, work, "2040")
    repo.review("metadata", year, "verified", "reader", evidence_ids=(proof,))
    candidate, proof = identifier(repo, work)
    repo.review("identifier", candidate, "accepted", "reader", evidence_ids=(proof,))
    edition = repo.propose_metadata(
        work, "edition_kind", "feature", SOURCE, edition_scope="feature"
    )
    subject = review_subject(
        "metadata",
        work_id=work,
        field_name="edition_kind",
        value_text="feature",
        edition_scope="feature",
    )
    proof = repo.add_evidence(
        OTHER, "direct", edition, subject, edition_scope="feature"
    )
    repo.review("metadata", edition, "verified", "reader", evidence_ids=(proof,))
    assert repo.verified_start_year(work) is None
    assert not repo.verified_identifiers(work)
    assert (
        repo.review_records("identifier", work)[0]["verification_status"] == "accepted"
    )


def test_app_sqlite_search_exposes_reviewed_label_only(database, monkeypatch):
    store, _ = database
    repo = store.metadata
    entity_id = character_id(store)
    label, proofs = add_alias(repo, entity_id, "별   항해자")
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(store.directory.parent))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run()
    app.radio[0].set_value("로컬 SQLite").run()
    load(app)
    search(app, "별 항해자", "캐릭터")
    assert any(notice.value == "해당하는 항목이 없습니다" for notice in app.info)
    repo.review("label", label, "reviewed", "reader", evidence_ids=proofs)
    app.run()
    assert not app.error, [item.value for item in app.error]
    # The snapshot is revalidated and old search state is discarded.
    search(app, "별 항해자", "캐릭터")
    assert any(
        "별   항해자" in item.value and SOURCE in item.value for item in app.caption
    )
    assert any(button.label.startswith("Mira") for button in app.button)
    next(
        button for button in app.button if button.label.startswith("Mira ·")
    ).click().run()
    assert any(item.value == "Mira" for item in app.header)
    assert not app.exception


def test_source_and_translation_rights_and_official_name(database, monkeypatch):
    store, _ = database
    repo = store.metadata
    entity_id = character_id(store)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        repo.propose_label("character", entity_id, "ko", "별", "alias", CORE)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        repo.propose_label("character", entity_id, "ko", "별", "translation", SOURCE)
    restricted = "synthetic:read-only"
    grant(monkeypatch, restricted, operations=("read_local",))
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        repo.register_source(restricted)
    label, proofs = add_alias(repo, entity_id, "별", label_kind="display")
    wrong = repo.add_evidence(
        OTHER,
        "alias",
        "fan-name",
        repo.evidence(proofs[0])["subject_key"],
        edition_scope="series",
    )
    with pytest.raises(ValueError, match="official"):
        repo.review("label", label, "reviewed", "reader", evidence_ids=(wrong,))
    repo.review("label", label, "reviewed", "reader", evidence_ids=proofs)
    assert repo.reviewed_labels("character", entity_id)[0]["label_text"] == "별"
    assert not repo.character_alias(entity_id)
    assert not repo.search("trope", "별")


def test_snapshot_preserves_survivors_and_rolls_back(database, tmp_path, monkeypatch):
    store, source = database
    repo = store.metadata
    first = character_id(store)
    removed = character_id(store, "Niko")
    work = store.load().resolve_work("Hollow Peak").work_id
    removed_work = store.load().resolve_work("Blue Vale").work_id
    for entity, name in ((first, "First Name"), (removed, "Second Name")):
        label, proofs = add_alias(repo, entity, name)
        repo.review("label", label, "reviewed", "reader", evidence_ids=proofs)
    for work_id, name in ((work, "f-1"), (removed_work, "f-2")):
        candidate, proof = identifier(repo, work_id, name)
        repo.review(
            "identifier", candidate, "accepted", "reader", evidence_ids=(proof,)
        )
    same_digest = repo.digests()
    store.ingest_csvs([source], media=["animated"])
    assert repo.digests() == same_digest
    updated = csv(tmp_path, monkeypatch, "updated", "Shared,1,Hollow Peak,Mira\n")
    with monkeypatch.context() as patch:
        from trope_atlas.data import store as store_module

        reconcile = store_module.reconcile_metadata

        def fail_after_reconcile(db):
            reconcile(db)
            raise DataLoadError("TEST_FAILURE")

        patch.setattr(store_module, "reconcile_metadata", fail_after_reconcile)
        with pytest.raises(DataLoadError, match="TEST_FAILURE"):
            store.ingest_csvs([updated], media=["animated"])
    assert repo.digests() == same_digest
    assert repo.verified_identifiers(removed_work)
    store.ingest_csvs([updated], media=["animated"])
    assert repo.character_alias(first)
    assert repo.verified_identifiers(work)
    assert not repo.character_alias(removed)
    assert not repo.verified_identifiers(removed_work)
    assert not repo.search("character", "Second Name")
    changed = csv(tmp_path, monkeypatch, "changed", "Shared,1,Hollow Peak,Mira II\n")
    store.ingest_csvs([changed], media=["animated"])
    assert not repo.character_alias(first)
    pending = repo.review_records("label", first)[0]
    assert pending["review_status"] == "proposed"
    with pytest.raises(ValueError, match="earlier entity"):
        repo.review(
            "label",
            pending["label_id"],
            "reviewed",
            "reader",
            evidence_ids=pending["evidence_ids"],
        )
    assert repo.verified_identifiers(work)
    with sqlite3.connect(store.path) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_snapshot_revision_replaces_same_locator_and_preserves_review(
    database, monkeypatch
):
    store, source = database
    first = character_id(store)
    label, proofs = add_alias(store.metadata, first, "Reviewed Name")
    store.metadata.review("label", label, "reviewed", "reader", evidence_ids=proofs)
    approved = _authorize(source, LOCAL_METADATA)
    source.write_text(HEADER + "New,1,Hollow Peak,Mira\n", encoding="utf-8")
    register_synthetic(monkeypatch, source, source_id=CORE)
    latest = replace(
        approved, revision="v2", hashes=_authorize(source, LOCAL_METADATA).hashes
    )
    monkeypatch.setitem(permissions._REVIEWED_GRANTS, source, latest)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.load()
    store.ingest_csvs([source], media=["animated"])
    assert store.metadata.character_alias(first)[0]["label_text"] == "Reviewed Name"
    assert store.load().trope_to_characters.keys() == {"New"}


@pytest.mark.parametrize(
    "tamper",
    [
        None,
        "UPDATE work SET source_work_title = 'Changed'",
        "CREATE TABLE unknown_schema (id INTEGER)",
    ],
)
def test_v1_migration_checks_original_seal_and_schema(tmp_path, monkeypatch, tamper):
    path = csv(tmp_path, monkeypatch, "v1", "Shared,1,Hollow Peak,Mira\n")
    store = SQLiteStore(tmp_path)
    key = store._key(create=True)
    batch = _Batch([(_authorize(path, LOCAL_METADATA), "animated")], _now())
    batch.read(4096)
    with sqlite3.connect(store.path) as db:
        db.execute("PRAGMA foreign_keys = ON")
        for sql in MIGRATIONS[1]:
            db.execute(sql)
        db.execute("PRAGMA user_version = 1")
        batch.write(db)
        store._seal(db, key, version=1)
        if tamper:
            db.execute(tamper)
    if tamper:
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            store.load()
    else:
        with monkeypatch.context() as patch:
            patch.delitem(permissions._SYNTHETIC_INPUTS, path)
            with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
                store.load()
        assert character_id(store)
        assert store.metadata.search("work", "hollow")[0].original == "Hollow Peak"
    with sqlite3.connect(store.path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1 if tamper else 2,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize(
    "tamper",
    [
        "UPDATE localized_label SET review_status = 'reviewed'",
        "UPDATE evidence SET edition_scope = 'other'",
        "UPDATE metadata_source SET grant_json = '{}'",
        "DROP VIEW character_alias",
    ],
)
def test_metadata_changes_break_store_seal(database, tamper):
    store, _ = database
    add_alias(store.metadata, character_id(store), "별")
    with sqlite3.connect(store.path) as db:
        db.execute(tamper)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.metadata.search("character", "별")
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.load()


@dataclass
class FixtureAdapter:
    kind: str
    source_id: str = SOURCE

    def observations(self):
        return (
            LinkObservation(
                "Hollow Peak", "row 1", "series", "animated", "fixture", "exact", "high"
            ),
            LinkObservation(
                " BLUE  VALE ",
                "row 2",
                "feature",
                "live",
                "fixture",
                "candidate",
                "broad",
            ),
        )


@pytest.mark.parametrize("kind", FIELDS[5:])
def test_adapter_contract_and_fixture_join(database, kind):
    store, _ = database
    repo = store.metadata
    work = store.load().resolve_work("Hollow Peak").work_id
    adapter = FixtureAdapter(kind)
    joined = candidates(
        adapter,
        [
            LinkTarget(work, "Hollow Peak", "animated", "series"),
            LinkTarget("target-2", "Blue Vale", "animated", "series"),
            LinkTarget("target-3", "blue vale", "live", "feature"),
        ],
    )
    assert [(row.entity_id, row.method, row.conflict) for row in joined] == [
        (work, "exact", False),
        ("target-2", "normalized", True),
        ("target-3", "normalized", True),
    ]
    if kind in {"gala_definition", "aloha_mapping"}:
        with pytest.raises(ValueError, match="work identifier"):
            stage_identifier(repo, adapter, joined[0])
    else:
        candidate_id = stage_identifier(repo, adapter, joined[0])
        assert (
            repo.review_records("identifier", work)[0]["candidate_id"] == candidate_id
        )
    assert not repo.verified_identifiers(work)


def test_adapter_denies_before_read(database):
    class Unauthorized(FixtureAdapter):
        def observations(self):
            pytest.fail("unauthorized adapter was read")

    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        candidates(Unauthorized("gala_definition", CORE), [])
