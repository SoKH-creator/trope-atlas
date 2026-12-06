from fractions import Fraction
from pathlib import Path
from unittest.mock import Mock

import pytest
from app_actions import apply, load, nav
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic
from test_d1_metadata import OTHER, SOURCE, grant, years

from trope_atlas.analysis.candidates import (
    Candidate,
    CandidateResult,
    CandidateSettings,
)
from trope_atlas.analysis.eras import (
    WorkYear,
    chronology,
    compare_eras,
    discover_eras,
    resolve_years,
    trends,
)
from trope_atlas.analysis.filters import AnalysisFilters
from trope_atlas.data import SQLiteStore, demo, load_csvs
from trope_atlas.data.local_confirmation import register_csv, revoke_csv
from trope_atlas.ui import eras, submission_scope

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    first = tmp_path / "a.csv"
    first.write_text(
        "feature,char_id,work,char_name\n"
        "A,1,Same,One\nB,1,Same,One\nA,2,Same,Two\nB,2,Same,Two\n"
        "A,3,Early,Three\nZ,4,Late,Four\n",
        encoding="utf8",
    )
    second = tmp_path / "b.csv"
    second.write_text(
        "feature,char_id,work,char_name\nA,1,Same,Other\n",
        encoding="utf8",
    )
    register_synthetic(monkeypatch, first, source_id="synthetic:era-a")
    register_synthetic(monkeypatch, second, source_id="synthetic:era-b")
    return first, second


def test_chronology_filters_and_local_marginals(corpus):
    dataset = load_csvs(corpus, media=("animated", "live"))
    same = dataset.resolve_work("Same", medium="animated")
    early = dataset.resolve_work("Early")
    late = dataset.resolve_work("Late")
    source = "synthetic:fixture"
    resolved = {
        key: WorkYear(year, True, (source,))
        for key, year in ((same, 1985), (early, 1980), (late, 2003))
    }
    filters = AnalysisFilters(medium="animated", work_keys=(same, early, late))
    scope = filters.scope(dataset)
    full = chronology(dataset, resolved, frozenset(dataset.characters))
    assert (full.population, len(full.unknown)) == (5, 1)
    assert dataset.characters[next(iter(full.unknown))].work_key != same
    selected = chronology(dataset, resolved, scope, (1983, 2005))
    assert [row.label for row in selected.eras] == [
        "1983–1989",
        "1990–1999",
        "2000–2005",
    ]
    assert len(selected.outside) == 1
    first = ("B",)
    rows, missing = trends(dataset, selected, (first, ("unknown",)))
    assert [
        (row.count, row.works, row.character_share, row.work_share) for row in rows
    ] == [
        (2, 1, 1, 1),
        (None, 0, None, None),
        (0, 0, 0, 0),
    ]
    assert missing[0].count == 0
    assert rows[0].max_work_share == 1
    empty = chronology(dataset, resolved, AnalysisFilters(work_keys=()).scope(dataset))
    assert empty.population == 0 and not empty.unknown
    assert not chronology(dataset, resolved, scope, (2070, 2080)).eras
    bounded, results = discover_eras(
        dataset,
        full,
        CandidateSettings(min_count=1, min_works=1, min_lift=0),
    )
    assert bounded.result_limit == 20
    assert list(results) == [1980, 2000]
    assert len(results[1980].candidates) == 1
    row = results[1980].candidates[0]
    assert (row.count, row.support, row.lift, row.work_count) == pytest.approx(
        (2, 2 / 3, 1, 1)
    )
    assert not compare_eras(results).edges


def test_exact_relations_and_display_cap():
    def result(combos):
        candidates = tuple(
            Candidate(tuple(combo), 1, 1, 1, 1, 1, 1) for combo in combos
        )
        return CandidateResult(1, 5, (), 1, 0, len(candidates), True, (), candidates)

    left = result(("ab",))
    right = result(("ac", "abc", "ab", "de", "aef"))
    relations = compare_eras({1980: left, 1990: right, 2010: left})
    assert (relations.pairs, relations.positive) == (5, 4)
    assert [
        relations.select(Fraction(n, d))[0]
        for n, d in ((0, 1), (1, 3), (1, 2), (2, 3), (1, 1))
    ] == [4, 3, 2, 2, 1]
    halves = compare_eras({1980: left, 1990: result(("ac", "ab", "abcd"))})
    assert {edge.similarity for edge in halves.edges} == {
        Fraction(1, 3),
        Fraction(1, 2),
        Fraction(1),
    }
    shared = next(edge for edge in halves.edges if edge.similarity == Fraction(1, 3))
    assert (shared.common, shared.earlier_only, shared.later_only) == (
        ("a",),
        ("b",),
        ("c",),
    )
    many = result(tuple(("core", str(i)) for i in range(20)))
    total, shown = compare_eras({1980: many, 1990: many}).select(Fraction(1, 3))
    assert total == 400 and len(shown) == 160


def test_sqlite_resolves_verified_direct_years_only(corpus, tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "sqlite")
    store.ingest_csvs(corpus, media=("animated", "live"))
    repo = store.metadata
    for source in (SOURCE, OTHER):
        grant(monkeypatch, source)
        repo.register_source(source)
    dataset = store.load()
    same = dataset.resolve_work("Same", medium="animated")
    other = dataset.resolve_work("Same", medium="live")
    record, proof = years(repo, same.work_id, "1985")
    years(repo, other.work_id, "1995")
    assert not resolve_years(dataset, repo)
    repo.review("metadata", record, "verified", "tester", evidence_ids=(proof,))
    assert resolve_years(dataset, repo) == {same: WorkYear(1985, False, (proof,))}
    edition, edition_proof = years(repo, same.work_id, "1986", edition="feature")
    repo.review(
        "metadata", edition, "verified", "tester", evidence_ids=(edition_proof,)
    )
    assert not resolve_years(dataset, repo)


def test_v1_has_fictional_years():
    dataset = load_csvs(demo.DEMO_FILES, media=demo.DEMO_MEDIA)
    resolved = resolve_years(dataset)
    assert resolved and all(record.fictional for record in resolved.values())


def test_gui_period_metrics_discovery_and_transfer(monkeypatch, tmp_path):
    monkeypatch.setattr(submission_scope, "SHOW_ERAS", True)
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    discover = Mock(wraps=eras.discover_eras)
    monkeypatch.setattr(eras, "discover_eras", discover)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.radio(key="dg_source").set_value("Trope Atlas 가상 캐릭터 시연").run()
    load(app)
    nav(app, eras.ERAS)
    assert any("기간 내 연도 확인 1,100명" in item.value for item in app.caption)
    state = app.session_state["dg_workspace"].eras
    _, chronology_result, _, _ = state.timeline_cache
    assert chronology_result.population == 1200
    assert len(chronology_result.unknown) == 100
    assert [era.label for era in chronology_result.eras][-1] == "2020–2026"
    assert [(len(era.members), era.works) for era in chronology_result.eras] == [
        (220, 22)
    ] * 5
    app.button(key="dg_row_timeline_work_1980").click().run()
    app.text_input(key="d6_year_query_work").set_value("202").run()
    assert state.selection["timeline_work"] == 1980
    assert not any(button.key == "dg_row_timeline_work_1980" for button in app.button)
    app.segmented_control(key="d6_mode").set_value("캐릭터").run()
    assert any(button.key == "dg_row_timeline_character_1980" for button in app.button)
    app.segmented_control(key="d6_mode").set_value("작품").run()
    work = next(
        button
        for button in app.button
        if button.key and button.key.startswith("d6_timeline_WorkKey")
    )
    work.click().run()
    assert not app.exception
    assert app.session_state["dg_route"] == "상세"
    app.button(key="dg_detail_back").click().run()
    assert not app.exception
    assert app.session_state["dg_workspace"].eras.selection["timeline_work"] == 1980

    app.selectbox(key="d6_target_timeline").set_value("수동 조합 탐색").run()
    app.button(key="d6_send_timeline").click().run()
    assert any("동일한 작품 범위" in item.value for item in app.caption)
    selected_works = app.multiselect(key="dg_transfer_works").value
    dataset = app.session_state["d1_synthetic_dataset"]
    assert (
        set().union(*(dataset.work_key_to_characters[key] for key in selected_works))
        == chronology_result.by_year[1980]
    )
    app.button(key="dg_transfer_cancel").click().run()
    assert state.selection["timeline_work"] == 1980
    app.button(key="d6_send_timeline").click().run()
    app.button(key="dg_transfer_confirm").click().run()
    assert app.multiselect(key="dg_캐릭터 유형 발견_works").value == selected_works
    app.button(key="dg_link_back").click().run()
    assert state.selection["timeline_work"] == 1980

    app.session_state["d6_tab"] = eras.TABS[1]
    app.run()
    app.segmented_control(key="d6_metric").set_value("작품 비율").run()
    applied_timeline = state.timeline_cache
    assert not any(button.label == "시대별 후보 탐색" for button in app.button)
    discover.assert_not_called()
    app.button(key="dg_row_trend_0:1980").click().run()
    assert not app.exception
    assert state.selection["trend"] == "0:1980"
    assert state.timeline_cache is applied_timeline
    timeline = app.session_state["dg_workspace"].eras.timeline_cache
    app.session_state["d6_tab"] = eras.TABS[2]
    app.run()
    next(
        button for button in app.button if button.label == "시대별 후보 탐색"
    ).click().run()
    assert not app.exception
    assert discover.call_count == 1
    assert any("조건 충족 581 · 표시 160" in item.value for item in app.caption)
    app.selectbox(key="d6_edge_limit").set_value(20).run()
    assert any("조건 충족 581 · 표시 20" in item.value for item in app.caption)
    app.segmented_control(key="d6_rows").set_value("관계").run()
    app.selectbox(key="d6_edge_rows_sort").set_value("구성 유사도 낮은 순").run()
    edge = next(
        button for button in app.button if (button.key or "").startswith("d6_row_e:")
    )
    edge.click().run()
    assert any("표시 한도 안에 우선 포함" in item.value for item in app.caption)
    app.select_slider(key="d6_threshold").set_value("1 · 100%").run()
    assert any("조건 충족 53 · 표시 20" in item.value for item in app.caption)
    assert any("선택을 해제" in item.value for item in app.info)
    assert not app.exception
    assert discover.call_count == 1
    assert app.session_state["dg_workspace"].eras.timeline_cache is timeline

    nav(app, "캐릭터 유형 발견")
    dataset = app.session_state["d1_synthetic_dataset"]
    keys = [
        dataset.stable_trope_id(name)
        for name in ("Justice Driven", "Rule Following", "Strict Enforcement")
    ]
    app.multiselect(key="dg_캐릭터 유형 발견_works").set_value([])
    app.multiselect(key="dg_manual_tropes").set_value(keys).run()
    apply(app, "캐릭터 유형 발견")
    app.button(key="d6_manual_transfer").click().run()
    app.button(key="dg_transfer_cancel").click().run()
    assert app.multiselect(key="dg_manual_tropes").value == keys
    app.button(key="d6_manual_transfer").click().run()
    app.button(key="dg_transfer_confirm").click().run()
    assert not app.exception
    assert set(app.session_state["dg_workspace"].eras.conditions.tropes) == set(keys)
    comparison = [
        dataset.stable_trope_id(name)
        for name in ("Justice Driven", "Independent Judgment", "Strict Enforcement")
    ]
    app.multiselect(key="d6_extra").set_value(comparison)
    next(button for button in app.button if button.label == "조건 적용").click().run()
    main, compare = state.timeline_cache[2]
    assert [row.count for row in main] == [30, 26, 16, 8, 4]
    assert [row.works for row in main] == [17, 17, 8, 6, 4]
    assert [row.count for row in compare] == [4, 12, 24, 28, 18]
    assert [row.era for row in main] == [row.era for row in compare]
    app.checkbox(key="d6_period").check()
    app.number_input(key="d6_start").set_value(2020)
    app.number_input(key="d6_end").set_value(2022)
    next(button for button in app.button if button.label == "조건 적용").click().run()
    assert not app.exception
    assert [
        era.label
        for era in app.session_state["dg_workspace"].eras.timeline_cache[1].eras
    ] == ["2020–2022"]

    timeline = state.timeline_cache[1]
    assert (
        sum(map(len, timeline.by_year.values())),
        len(timeline.unknown),
        len(timeline.outside),
    ) == (120, 100, 980)
    app.checkbox(key="d6_all").uncheck()
    next(button for button in app.button if button.label == "조건 적용").click().run()
    assert state.conditions.filters.work_keys == ()
    next(button for button in app.button if button.label == "초기화").click().run()
    assert state.conditions.filters.work_keys == ()
    assert app.checkbox(key="d6_all").value
    next(
        button for button in app.button if button.label == "조건 편집 취소"
    ).click().run()
    assert not app.checkbox(key="d6_all").value
    assert state.period == (2020, 2022)


@pytest.mark.parametrize("mutation", ["permission", "file", "seal"])
def test_d6_invalid_snapshot_hides_results(tmp_path, monkeypatch, mutation):
    monkeypatch.setattr(submission_scope, "SHOW_ERAS", True)
    path = tmp_path / "user.csv"
    path.write_text("feature,char_id,work,char_name\nA,1,Same,One\n", encoding="utf8")
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path / "store"))
    source = "user:d6-eras"
    register_csv(path, source, confirmed=True)
    store = SQLiteStore()
    store.ingest_csvs((path,), media=("live",))
    app = AppTest.from_file(APP).run()
    app.radio(key="dg_source").set_value("로컬 SQLite").run()
    load(app)
    nav(app, eras.ERAS)
    assert any("확인된 작품 시작 연도가 없습니다" in item.value for item in app.info)
    if mutation == "permission":
        revoke_csv(source)
    elif mutation == "file":
        path.write_text("changed", encoding="utf8")
    else:
        with store._transaction(write=True) as (db, _):
            db.execute("UPDATE character SET source_name = 'changed'")
    app.run()
    assert not app.exception
    assert app.error and not app.get("plotly_chart")
    assert "dg_workspace" not in app.session_state
