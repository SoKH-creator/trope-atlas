from pathlib import Path
from uuid import UUID

import pytest
from app_actions import ANALYSIS, apply, load, nav, reload
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.analysis.comparison import summarize_scope, work_scope
from trope_atlas.data import (
    AmbiguousLegacyIDError,
    AmbiguousWorkError,
    Character,
    DataLoadError,
    WorkKey,
    load_aloha_zip,
    load_csv,
    load_csvs,
    resolve_data_dir,
    stable_id,
)
from trope_atlas.data.search import get_character_detail
from trope_atlas.ui import home

HEADER = "feature,char_id,work,char_name\n"


def make_csv(monkeypatch, path, rows, source_id="synthetic:d1"):
    path.write_text(HEADER + "".join(rows), encoding="utf-8")
    register_synthetic(monkeypatch, path, source_id=source_id)
    return path


def test_id_v1_uses_original_keys_and_survives_revision(monkeypatch, tmp_path):
    rows = [" A ,001,유리 항구,미라\n", "B,001,유리 항구,미라\n"]
    original = make_csv(monkeypatch, tmp_path / "original.csv", rows)
    revised = make_csv(
        monkeypatch,
        tmp_path / "revised.csv",
        [rows[1], rows[0], "C,001,유리 항구,미라\n"],
    )
    extra = make_csv(monkeypatch, tmp_path / "extra.csv", ["D,002,다른 항구,준\n"])
    first = load_csvs([original, extra])
    second = load_csvs([extra, revised])
    a, b = first.characters["001"], second.characters["001"]
    assert a == b
    assert a.internal_id == stable_id("character", "synthetic:d1", "001")
    assert a.internal_id == "59e26688-9440-5654-9f11-ff9dad373efb"
    assert UUID(a.internal_id).version == 5
    assert a.work_key == b.work_key
    assert (
        first.trope_ids["synthetic:d1", " A "]
        == second.trope_ids["synthetic:d1", " A "]
    )
    assert (
        stable_id("trope", "synthetic:d1", "A")
        != first.trope_ids["synthetic:d1", " A "]
    )
    assert first.character_to_tropes["001"] == {" A ", "B"}
    assert second.character_to_tropes["001"] == {" A ", "B", "C"}
    assert get_character_detail(first, a.internal_id).character == a
    assert Character("001", "미라", "유리 항구", "unknown").char_id == "001"


def test_work_key_scope_and_f10(tmp_path, monkeypatch):
    animated = make_csv(
        monkeypatch,
        tmp_path / "char_features_animated.csv",
        [
            "A,1,Glass Harbor,Mira\n",
            "B,1,Glass Harbor,Mira\n",
            "B,2,Glass Harbor,Jun\n",
        ],
    )
    live = make_csv(
        monkeypatch,
        tmp_path / "char_features_live.csv",
        ["A,3,Glass Harbor,Ada\n", "B,3,Glass Harbor,Ada\n"],
    )
    data = load_csvs([animated, live])
    a = data.resolve_work("Glass Harbor", medium="animated")
    b = data.resolve_work("Glass Harbor", medium="live")
    assert (a.medium, b.medium) == ("animated", "live")
    assert a.work_id != b.work_id
    assert data.scope(works=("Glass Harbor",)) == {"1", "2", "3"}
    assert data.scope(works=("Glass Harbor",), work_keys=[a]) == {"1", "2"}
    assert data.scope(media=("live",), work_keys=[a]) == set()
    assert data.scope(work_keys=[WorkKey("live", a.work_id)]) == set()
    assert AnalysisFilters(work_keys=()).scope(data) == set()
    assert AnalysisFilters().scope(data) is None
    for key, count in ((a, 2), (b, 1)):
        selected = AnalysisFilters(work_keys=(key,)).scope(data)
        assert selected == work_scope(data, [key])
        result = summarize_scope(data, "A", "B", selected)
        assert result.association.character_count == count
        assert result.evidence_by_work_key == ((key, 1),)
    assert data.scope(work_keys=()) == data.scope(works=["missing"]) == set()
    with pytest.raises(AmbiguousWorkError):
        data.resolve_work("Glass Harbor")
    with pytest.raises(KeyError):
        data.resolve_work("missing")


def test_distinct_sources_keep_same_medium_title_and_legacy_id_separate(
    tmp_path, monkeypatch
):
    left = make_csv(
        monkeypatch,
        tmp_path / "left.csv",
        ["A,1,Glass Harbor,Mira\n"],
        "synthetic:left",
    )
    right = make_csv(
        monkeypatch,
        tmp_path / "right.csv",
        ["B,1,Glass Harbor,Mira\n", "C,2,Glass Harbor,Ada\n"],
        "synthetic:right",
    )
    single = load_csv(left, medium="animated")
    data = load_csvs([left, right], media=["animated", "animated"])
    assert len(data.characters) == 3
    assert len(data.work_titles) == 2
    assert set(data.characters) == {c.internal_id for c in data.characters.values()}
    assert data.scope(works=["Glass Harbor"]) == work_scope(
        data, [("animated", "Glass Harbor")]
    )
    assert single.characters["1"].internal_id in data.characters
    assert get_character_detail(data, "2").character.source_id == "synthetic:right"
    assert get_character_detail(data, "missing") is None
    with pytest.raises(AmbiguousLegacyIDError):
        get_character_detail(data, "1")
    with pytest.raises(AmbiguousWorkError):
        data.resolve_work("Glass Harbor", medium="animated")


def test_f10_and_trope_lookup_preserve_distinct_sources(tmp_path, monkeypatch):
    left = make_csv(
        monkeypatch,
        tmp_path / "left.csv",
        ["A,1,Glass Harbor,Mira\n", "B,1,Glass Harbor,Mira\n"],
        "synthetic:left",
    )
    right = make_csv(
        monkeypatch,
        tmp_path / "right.csv",
        ["A,1,Glass Harbor,Ada\n", "C,1,Glass Harbor,Ada\n"],
        "synthetic:right",
    )
    data = load_csvs([left, right], media=["animated", "animated"])
    a = data.trope_ids["synthetic:left", "A"]
    assert data.trope_label(a) == "A"
    keys = {
        character.source_id: character.work_key
        for character in data.characters.values()
    }
    summary = summarize_scope(data, a, "B", data.scope())
    assert summary.association.character_count == 2
    assert summary.evidence_by_work_key == ((keys["synthetic:left"], 1),)
    with pytest.raises(AmbiguousLegacyIDError):
        data.matching_characters(["A"])
    for key, expected in [(keys["synthetic:left"], 1), (keys["synthetic:right"], 0)]:
        result = summarize_scope(data, a, "B", work_scope(data, [key]))
        assert result.association.character_count == 1
        assert result.association.cooccurrence_count == expected


def test_gate_denies_unregistered_paths_before_io(tmp_path, monkeypatch):
    path = make_csv(
        monkeypatch, tmp_path / "registered.csv", ["A,1,Glass Harbor,Mira\n"]
    )
    blocked = tmp_path / "raw_data.zip"
    with monkeypatch.context() as patch:

        def forbidden(*args, **kwargs):
            pytest.fail("An unregistered file reached a filesystem operation")

        patch.setattr(Path, "open", forbidden)
        patch.setattr(Path, "stat", forbidden)
        patch.setattr(Path, "resolve", forbidden)
        for loader in (load_csv, load_aloha_zip):
            with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
                loader(blocked)
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            load_csvs([blocked, path])
    path.write_text(HEADER + "B,1,Glass Harbor,Mira\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="SOURCE_FILE_HASH_MISMATCH"):
        load_csv(path)


def test_resolver_precedence_and_local_paths(monkeypatch, tmp_path):
    monkeypatch.delenv("TROPE_ATLAS_DATA_DIR", raising=False)
    assert resolve_data_dir() == Path(__file__).resolve().parents[1] / "data"
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path / "env"))
    assert resolve_data_dir() == tmp_path / "env"
    assert resolve_data_dir(tmp_path / "explicit") == tmp_path / "explicit"
    assert resolve_data_dir("~/fixture") == Path.home() / "fixture"
    for path in ("relative", "https://example.test/data", "//server/share"):
        with pytest.raises(ValueError, match="absolute local"):
            resolve_data_dir(path)


def test_reload_invalidates_applied_work_keys_and_comparison(monkeypatch, tmp_path):
    path = make_csv(
        monkeypatch,
        tmp_path / "fixture.csv",
        ["A,1,Keep,Mira\n", "B,1,Keep,Mira\n", "A,2,Remove,Ada\n"],
    )
    data = load_csv(path)
    keep, remove = data.resolve_work("Keep"), data.resolve_work("Remove")
    monkeypatch.setattr(home, "_load_dataset", lambda source: load_csv(path))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    load(app)
    nav(app, ANALYSIS)
    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value([keep, remove]).run()
    app.selectbox(key="trope_a").set_value(data.stable_trope_id("A"))
    app.selectbox(key="trope_b").set_value(data.stable_trope_id("B")).run()
    apply(app)
    app.checkbox(key="comparison_open").check().run()
    app.multiselect(key="작품 집합 1").set_value([keep, remove]).run()
    make_csv(monkeypatch, path, ["A,1,Keep,Mira\n", "B,1,Keep,Mira\n"])
    reload(app)
    nav(app, ANALYSIS)
    assert not app.exception
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").value == []
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").options == ["미확인 · Keep"]
    assert app.selectbox(key="trope_a").value is None
    assert not app.metric


def test_bundled_media_demo_in_app():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    app.radio[0].set_value("매체 비교 합성 예제").run()
    load(app)
    nav(app, ANALYSIS)
    assert not app.exception
    dataset = app.session_state["d1_synthetic_dataset"]
    assert len(dataset.characters) == 6
    animated = dataset.resolve_work("Glass Harbor", medium="animated")
    live = dataset.resolve_work("Glass Harbor", medium="live")
    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value([animated]).run()
    apply(app)
    assert any("분모 2명" in caption.value for caption in app.caption)
    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value([live]).run()
    apply(app)
    assert any("분모 1명" in caption.value for caption in app.caption)
