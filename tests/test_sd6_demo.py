from collections import Counter
from pathlib import Path

import pytest
from app_actions import load, nav, search
from streamlit.testing.v1 import AppTest

from trope_atlas.analysis import (
    AnalysisFilters,
    analyze_association,
    analyze_frequent_pairs,
)
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import DataLoadError, SQLiteStore, demo, load_csvs
from trope_atlas.ui.catalog import build_catalog, search_catalog
from trope_atlas.ui.start_settings import save_start_choice


@pytest.fixture(scope="module")
def dataset():
    return load_csvs(demo.DEMO_V2_FILES, media=demo.DEMO_MEDIA)


def test_v2_load_and_search(dataset):
    catalog = build_catalog(dataset)
    characters, works, tropes = (
        catalog[kind] for kind in ("character", "work", "trope")
    )
    assert (len(characters), len(works), len(tropes)) == (1200, 120, 100)
    assert dataset.report.mapping_count == 12000
    assert dataset.report.duplicate_rows == 0
    assert len(dataset.work_to_characters) == 118
    assert {work.characters for work in works.values()} == {10}
    assert Counter(item.medium for item in works.values()) == {
        "animated": 60,
        "live": 60,
    }
    assert Counter(item.medium for item in characters.values()) == {
        "animated": 600,
        "live": 600,
    }
    assert [
        Counter(item.tropes for item in characters.values())[n] for n in range(6, 15)
    ] == [60, 100, 160, 180, 200, 180, 160, 100, 60]
    assert sum(bool(e.aliases) for e in works.values()) == 20
    assert sum(bool(e.aliases) for e in characters.values()) == 100
    assert Counter(e.year // 10 * 10 if e.year else None for e in works.values()) == {
        1980: 22,
        1990: 22,
        2000: 22,
        2010: 22,
        2020: 22,
        None: 10,
    }
    for title in ("새벽의 증언", "The Silent Assembly"):
        assert {e.medium for e in search_catalog(works.values(), title)} == {
            "animated",
            "live",
        }
    dawn = search_catalog(works.values(), "Testimony at Dawn")
    assert len(dawn) == 2 and {e.year for e in dawn} == {1988}
    assert len(dataset.scope(work_keys=tuple(e.key for e in dawn))) == 20
    assert len(dataset.scope(work_keys=(dawn[0].key,))) == 10
    assert len(dataset.scope(works=("Testimony at Dawn",))) == 20
    assert len(dataset.scope(works=("Testimony at Dawn",), media=("animated",))) == 10
    assert not dataset.scope(work_keys=())
    for alias in ("Dawn Testimony", "새벽 증언"):
        assert search_catalog(works.values(), alias)[0].medium == "animated"

    def raw_id(entry):
        character = dataset.characters[dataset.resolve_character_id(entry.key)]
        return character.source_char_id or character.char_id

    for alias in ("Rena", "레나"):
        possible = search_catalog(characters.values(), alias)
        exact = [entry for entry in possible if alias in entry.aliases]
        assert "v2-animated-004-05" in {raw_id(entry) for entry in exact}
        assert possible[: len(exact)] == exact
    hits = search_catalog(characters.values(), "Han Juwon")
    assert {raw_id(e) for e in hits} == {"v2-animated-001-01", "v2-live-061-02"}
    assert len(Counter(e.original for e in characters.values())) == 1194
    assert search_catalog(works.values(), "The City of Unsynced Clocks")[0].year is None
    assert (
        search_catalog(tropes.values(), "정의 중시")[0]
        == search_catalog(tropes.values(), "Justice Driven")[0]
    )
    assert {e.original: (e.korean, e.definition) for e in tropes.values()} == {
        e["name_en"]: (e["name_ko"], e["definition_ko"])
        for e in demo.fictional_metadata(demo.DEMO_V2_SOURCE)["tropes"]
    }


@pytest.mark.parametrize(
    ("medium", "names", "counts", "metrics"),
    [
        (
            None,
            ("Glasses Wearing", "Musical Performance"),
            (1200, 360, 400, 120),
            (120, 0.10, 1),
        ),
        (
            "animated",
            ("Close Combat Skill", "Risk Taking"),
            (600, 180, 240, 132),
            (72, 0.22, 11 / 6),
        ),
        (
            "live",
            ("Close Combat Skill", "Risk Taking"),
            (600, 96, 180, 48),
            (28.8, 0.08, 5 / 3),
        ),
        (
            None,
            ("Sole Survivor", "Loss of Homeland"),
            (1200, 3, 70, 2),
            (0.175, 2 / 1200, 2 / 0.175),
        ),
    ],
)
def test_v2_association(dataset, medium, names, counts, metrics):
    scope = AnalysisFilters(medium=medium, min_cooccurrence=5).scope(dataset)
    result = analyze_association(dataset, *names, scope=scope)
    assert (
        result.character_count,
        result.count_a,
        result.count_b,
        result.cooccurrence_count,
    ) == counts
    assert (result.expected, result.support, result.lift) == pytest.approx(metrics)
    assert len(dataset.matching_characters(names, scope=scope)) == counts[-1]
    if names[0] == "Glasses Wearing":
        assert (result.confidence_a_to_b, result.confidence_b_to_a) == pytest.approx(
            (1 / 3, 0.3)
        )


def test_v2_pair_filters_and_work_counts(dataset):
    rare = {"Sole Survivor", "Loss of Homeland"}
    for minimum in (1, 5):
        result = analyze_frequent_pairs(dataset, min_cooccurrence=minimum, limit=5000)
        assert result.character_count == 1200
        assert any({pair.trope_a, pair.trope_b} == rare for pair in result.pairs) == (
            minimum == 1
        )
    for names, counts in [
        (("Justice Driven", "Independent Judgment"), (229, 106)),
        (("Justice Driven", "Strict Enforcement"), (226, 102)),
        (("Justice Driven", "Strict Enforcement", "Law Enforcer"), (150, 81)),
        (
            (
                "Justice Driven",
                "Enjoyment of Combat",
                "Strict Enforcement",
                "Law Enforcer",
            ),
            (107, 65),
        ),
    ]:
        ids = dataset.matching_characters(names)
        assert (len(ids), len({dataset.characters[i].work_key for i in ids})) == counts
    ids = dataset.matching_characters(("Criminal Organization Member",))
    counts = Counter(dataset.characters[i].work_key for i in ids)
    assert sorted(counts.values(), reverse=True) == [7, 5, 4, 3, 3, 2]


@pytest.mark.parametrize("filename", tuple(demo.DEMO_V2_HASHES))
def test_v2_corrupt_or_missing_input_is_blocked(filename, monkeypatch):
    original = Path.open
    bad_path = demo.DEMO_V2_DIR / filename

    for deleted in (False, True):

        def altered(path, *args, **kwargs):
            if path == bad_path:
                if deleted:
                    raise FileNotFoundError(filename)
                from io import BytesIO

                with original(path, "rb") as stream:
                    return BytesIO(stream.read() + b"!")
            return original(path, *args, **kwargs)

        with monkeypatch.context() as ctx:
            ctx.setattr(Path, "open", altered)
            with pytest.raises(
                DataLoadError, match="SOURCE_FILE_(HASH_MISMATCH|UNREADABLE)"
            ):
                load_csvs(demo.DEMO_V2_FILES, media=demo.DEMO_MEDIA)


def test_v2_storage_and_cache(dataset, tmp_path):
    store = SQLiteStore(tmp_path / "v2")
    v1 = SQLiteStore(tmp_path / "v1")
    v1.ingest_csvs(demo.DEMO_FILES, media=demo.DEMO_MEDIA)
    store.ingest_csvs(demo.DEMO_V2_FILES, media=demo.DEMO_MEDIA)
    loaded, fingerprint = store.load_snapshot()
    assert loaded.trope_ids == dataset.trope_ids
    assert build_catalog(loaded) == build_catalog(dataset)
    store.ingest_csvs(demo.DEMO_V2_FILES, media=demo.DEMO_MEDIA)
    assert store.load().trope_ids == loaded.trope_ids
    assert store.fingerprint() == fingerprint != v1.fingerprint()
    cached = StoreAnalysis.load(store)
    assert (
        cached.summary()
        == cached.summary()
        == StoreAnalysis.load(store, enabled=False).summary()
    )
    assert cached.summary().report.character_count == 1200


def test_v2_app_and_saved_v1(tmp_path, monkeypatch):
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    save_start_choice("소금유리 연대기 시연")
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run()
    assert not app.metric
    next(b for b in app.button if b.label == "준비된 데이터로 시작").click().run()
    assert app.session_state["data_source"] == "소금유리 연대기 시연"
    nav(app, "데이터 관리")
    app.radio(key="dg_source").set_value(demo.DEMO_V2_NAME).run()
    load(app)
    assert not app.exception
    assert {metric.value for metric in app.metric} == {"1,200", "120", "100", "12,000"}
    search(app, "새벽의 증언")
    descriptions = [item.value for item in app.markdown]
    assert any("애니메이션" in item and "1988" in item for item in descriptions)
    assert any("실사" in item and "1988" in item for item in descriptions)
    nav(app, "캐릭터 분포도")
    assert not app.exception


def test_v2_future_data_contract(dataset):
    works = build_catalog(dataset)["work"]
    groups = {
        char_id: (works[character.work_key].year or 0) // 10 * 10
        for char_id, character in dataset.characters.items()
    }
    assert Counter(groups.values()) == {
        1980: 220,
        1990: 220,
        2000: 220,
        2010: 220,
        2020: 220,
        0: 100,
    }
    for names, expected in [
        (
            ("Justice Driven", "Rule Following", "Strict Enforcement"),
            (30, 26, 16, 8, 4, 6),
        ),
        (
            ("Justice Driven", "Independent Judgment", "Strict Enforcement"),
            (4, 12, 24, 28, 18, 6),
        ),
        (
            ("Justice Driven", "Independent Judgment", "Distrust of Authority"),
            (2, 4, 8, 18, 32, 6),
        ),
        (
            ("Long Term Planning", "Emotional Restraint", "Strategic Thinking"),
            (12, 12, 12, 12, 12, 4),
        ),
        (
            (
                "Long Term Planning",
                "Emotional Restraint",
                "Strategic Thinking",
                "Manipulation of Others",
            ),
            (6, 6, 6, 6, 6, 2),
        ),
    ]:
        counts = Counter(groups[i] for i in dataset.matching_characters(names))
        assert (
            tuple(counts[era] for era in (1980, 1990, 2000, 2010, 2020, 0)) == expected
        )
    axes = (
        "Justice Driven",
        "Sense of Duty",
        "Strict Enforcement",
        "Enjoyment of Combat",
        "Violent Resolution",
        "Risk Taking",
    )
    assert {
        dataset.characters[i].char_id for i in dataset.matching_characters(axes)
    } == {"v2-animated-028-04"}
    covered = set().union(*(dataset.trope_postings(trope) for trope in axes))
    assert len(covered) == 823


def test_v2_digest_cannot_be_registered(tmp_path):
    from trope_atlas.data.local_confirmation import register_csv

    unofficial = tmp_path / "copied.csv"
    unofficial.write_bytes(demo.DEMO_V2_FILES[0].read_bytes())
    with pytest.raises(DataLoadError):
        load_csvs((unofficial,), media=("animated",))
    for source in ("user:copy", demo.DEMO_V2_SOURCE):
        with pytest.raises(DataLoadError):
            register_csv(unofficial, source, confirmed=True, data_dir=tmp_path)
