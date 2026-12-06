from dataclasses import replace
from fractions import Fraction
from importlib.metadata import version
from pathlib import Path
from unittest.mock import Mock

import pytest
from app_actions import DISCOVERY, apply, click_text, load, nav
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.analysis.character_map import CharacterVectors, Embedding
from trope_atlas.data import SQLiteStore, load_csv, load_csvs, permissions
from trope_atlas.data.demo import DEMO_MEDIA, DEMO_V2_FILES
from trope_atlas.data.local_confirmation import register_csv
from trope_atlas.data.model import Character
from trope_atlas.ui import submission_scope
from trope_atlas.ui.character_map import DISPLAY, MAP

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def small(tmp_path, monkeypatch):
    path = tmp_path / "d5.csv"
    path.write_text(
        "feature,char_id,work,char_name\n"
        "Hero,a,One,A\nHero,a,One,A\nLoyal,a,One,A\n"
        "Hero,b,One,B\nLoyal,b,One,B\nHero,c,Two,C\n"
        "Funny,d,Two,D\n",
        encoding="utf8",
    )
    register_synthetic(monkeypatch, path, source_id="synthetic:d5")
    return path, load_csv(path, medium="animated")


def test_sparse_similarity_and_exact_ties(small):
    _, dataset = small
    dataset = replace(
        dataset,
        characters={**dataset.characters, "e": Character("e", "E", "Two", "animated")},
    )
    vectors = CharacterVectors(dataset)
    ids = {char.char_id: char.internal_id for char in dataset.characters.values()}
    hero, loyal, funny = (
        dataset.stable_trope_id(name) for name in ("Hero", "Loyal", "Funny")
    )
    assert vectors.ids == tuple(sorted(ids.values()))
    assert vectors.features == tuple(sorted((hero, loyal, funny)))
    assert vectors.matrix.shape == (5, 3)
    assert vectors.matrix.nnz == 6
    assert vectors.matrix.has_canonical_format
    rows = vectors.similar(ids["a"], vectors.ids)
    assert [row.character_id for row in rows] == [ids[k] for k in "bcde"]
    assert rows[0].cosine == rows[0].jaccard == 1
    assert set(rows[0].shared) == {hero, loyal}
    assert rows[1].cosine == pytest.approx(2**-0.5)
    assert rows[1].jaccard == 0.5
    assert (rows[3].cosine, rows[3].jaccard) == (None, 0)
    assert not vectors.similar(ids["e"], (ids["e"],))
    groups = vectors.compare(vectors.ids, [hero, hero, loyal], [hero])
    assert {(row.x, row.y): set(row.members) for row in groups} == {
        (1, 1): {ids["a"], ids["b"]},
        (Fraction(1, 2), 1): {ids["c"]},
        (0, 0): {ids["d"], ids["e"]},
    }
    assert not vectors.compare((), (hero,), (loyal,))
    assert not vectors.compare(vectors.ids, (), (loyal,))
    with pytest.raises(KeyError):
        vectors.compare(vectors.ids, ("Hero",), (loyal,))
    assert set(
        vectors.scoped_ids(dataset.scope(work_keys=(dataset.resolve_work("One"),)))
    ) == {ids["a"], ids["b"]}
    assert vectors.scoped_ids(frozenset()) == ()


def test_map_handles_degenerate_populations(small):
    _, dataset = small
    for size in range(3):
        characters = dict(list(dataset.characters.items())[:size])
        small_dataset = replace(dataset, characters=characters)
        assert CharacterVectors(small_dataset).fit_map().reason
    mapped = CharacterVectors(dataset)
    assert mapped.map_identity("one") != mapped.map_identity("two")
    assert version("umap-learn") in mapped.map_identity("one")[-1]
    assert mapped.fit_subset(mapped.ids[:2]).reason
    assert mapped.fit_subset(str(n) for n in range(251)).reason
    all_hero = replace(
        dataset,
        character_to_tropes=dict.fromkeys(dataset.characters, frozenset({"Hero"})),
    )
    assert CharacterVectors(all_hero).fit_map().reason


def test_v2_axes_and_identical_vectors():
    dataset = load_csvs(DEMO_V2_FILES, media=DEMO_MEDIA)
    vectors = CharacterVectors(dataset)
    names = (
        "Justice Driven",
        "Sense of Duty",
        "Strict Enforcement",
        "Enjoyment of Combat",
        "Violent Resolution",
        "Risk Taking",
    )
    keys = tuple(map(dataset.stable_trope_id, names))
    groups = vectors.compare(vectors.ids, keys[:3], keys[3:])
    grid = [[0] * 4 for _ in range(4)]
    for group in groups:
        grid[int(group.x * 3)][int(group.y * 3)] = len(group.members)
    assert grid == [
        [377, 211, 20, 0],
        [175, 121, 15, 6],
        [52, 53, 56, 16],
        [66, 26, 5, 1],
    ]
    # Establish duplicates through the forward raw label sets, independently of the CSR.
    seen = {}
    for key, tropes in dataset.character_to_tropes.items():
        if tropes in seen:
            left, right = key, seen[tropes]
            break
        seen[tropes] = key
    a, b = (dataset.characters[key].internal_id for key in (left, right))
    (row,) = vectors.similar(a, (a, b))
    assert row.cosine == row.jaccard == 1
    assert row.character_id == b != a
    assert {
        dataset.trope_label(key) for key in row.shared
    } == dataset.character_to_tropes[left]
    assert vectors.keys[row.character_id] == right


def fake_fit(self):
    return Embedding(
        tuple((key, float(i), 0.0) for i, key in enumerate(self.ids)),
        components=2,
        neighbors=2,
    )


def test_gui_axes_filter_transfer_and_no_map_refit(monkeypatch, tmp_path):
    monkeypatch.setattr(submission_scope, "SHOW_TRAIT_COMPARISON", True)
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    fit = Mock(side_effect=fake_fit)
    monkeypatch.setattr(CharacterVectors, "fit_map", lambda self: fit(self))
    app = AppTest.from_file(APP).run()
    app.radio(key="dg_source").set_value("Trope Atlas 가상 캐릭터 시연").run()
    load(app)
    nav(app, MAP)
    assert [tab.label for tab in app.tabs] == ["전체 캐릭터 지도", "캐릭터 특성 비교"]
    assert not fit.call_count
    app.radio(key="d5_projection").set_value("부분집합 t-SNE").run()
    assert app.button(key="d5_fit_subset").disabled
    assert any("표시만 제한하는 것은" in item.value for item in app.info)
    app.radio(key="d5_projection").set_value("UMAP").run()
    state = app.session_state["dg_workspace"].character_map
    entry = state.vectors.dataset.characters[state.vectors.keys[state.vectors.ids[0]]]
    app.text_input(key="d5_character_query").set_value(entry.char_name).run()
    app.button(key=f"d5_search_result_{entry.internal_id}").click().run()
    assert state.selections["character"] == entry.internal_id
    assert not fit.call_count
    similar = [
        b for b in app.button if (b.key or "").startswith("dg_row_d5_similarity_")
    ]
    assert len(similar) == 10
    similar[0].click().run()
    assert state.selections["d5_similarity"] != entry.internal_id
    assert state.selections["character"] == entry.internal_id
    original = state.similarity_cache
    app.button(key="dg_sort_d5_similarity_Jaccard").click().run()
    assert state.similarity_cache is original
    app.button(key="d5_similar_work").click().run()
    assert app.session_state["dg_route"] == "상세"
    nav(app, MAP)
    app.button(key="d5_fit_map").click().run()
    app.button(key="d5_fit_map").click().run()
    assert fit.call_count == 1
    assert not any(button.key == "d5_example" for button in app.button)
    app.session_state["d5_tab"] = "캐릭터 특성 비교"
    app.run()
    assert not any(button.key == "d5_fit_map" for button in app.button)
    app.button(key="d5_example").click().run()
    assert any("표시 823명" in item.value for item in app.caption)
    assert any("양축 0점 377명" in item.value for item in app.caption)
    app.button(key="dg_sort_group_표시 인원").click().run()
    app.button(key="dg_row_group_2/3 · 2/3").click().run()
    assert any("해당 좌표 56명 · 표시 56명" in item.value for item in app.caption)
    members = [b for b in app.button if (b.key or "").startswith("dg_row_d5_member_")]
    assert len(members) == 10
    members[0].click().run()
    assert state.selections["group"] == "2/3 · 2/3"
    assert any("X축 일치 트로프 · 2/3" == item.value for item in app.caption)
    assert app.button(key="d5_axes_detail")
    app.checkbox(key="d5_zero").check().run()
    assert any("표시 1,200명" in item.value for item in app.caption)
    app.selectbox(key="d5_cond_medium").set_value("animated")
    click_text(app, "범위 적용")
    assert any("분석 범위 600명" in item.value for item in app.caption)
    app.session_state["d5_tab"] = "전체 캐릭터 지도"
    app.run()
    app.button(key="d5_fit_map").click().run()
    assert fit.call_count == 1
    nav(app, DISCOVERY)
    dataset = app.session_state["d1_synthetic_dataset"]
    keys = [
        dataset.stable_trope_id(name)
        for name in ("Justice Driven", "Sense of Duty", "Strict Enforcement")
    ]
    app.multiselect(key="dg_manual_tropes").set_value(keys).run()
    apply(app, DISCOVERY)
    app.button(key="d5_manual_transfer").click().run()
    assert app.button(key="dg_transfer_confirm").disabled
    app.button(key="dg_transfer_cancel").click().run()
    assert app.multiselect(key="dg_manual_tropes").value == keys
    app.button(key="d5_manual_transfer").click().run()
    app.selectbox(key="d5_transfer_mode").set_value(DISPLAY).run()
    app.button(key="dg_transfer_confirm").click().run()
    assert not app.exception
    state = app.session_state["dg_workspace"].character_map
    assert state.conditions.tropes == tuple(keys)
    assert state.conditions.mode == DISPLAY
    assert state.axes[0] == tuple(keys)
    assert fit.call_count == 1


@pytest.mark.parametrize("tamper", ["file", "seal", "permission"])
def test_map_cache_is_discarded_on_invalid_snapshot(
    small, monkeypatch, tmp_path, tamper
):
    path, _ = small
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path / "store"))
    monkeypatch.setattr(CharacterVectors, "fit_map", fake_fit)
    store = SQLiteStore()
    if tamper == "file":
        monkeypatch.delitem(permissions._SYNTHETIC_INPUTS, path)
        register_csv(path, "user:d5-test", confirmed=True)
    store.ingest_csvs((path,), media=("animated",))
    app = AppTest.from_file(APP).run()
    app.radio(key="dg_source").set_value("로컬 SQLite").run()
    load(app)
    nav(app, MAP)
    app.button(key="d5_fit_map").click().run()
    assert app.get("plotly_chart")
    if tamper == "seal":
        with store._transaction(write=True) as (db, _):
            db.execute("UPDATE character SET source_name = 'changed'")
    elif tamper == "file":
        path.write_text("changed", encoding="utf8")
    else:
        monkeypatch.delitem(permissions._SYNTHETIC_INPUTS, path)
    app.run()
    assert not app.exception
    assert app.error and not app.get("plotly_chart")
    assert "dg_workspace" not in app.session_state
