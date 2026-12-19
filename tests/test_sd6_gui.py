from app_actions import ANALYSIS, DISCOVERY, apply, load, nav, search
from streamlit.testing.v1 import AppTest

from trope_atlas.data.demo import DEMO_MEDIA, DEMO_V2_FILES
from trope_atlas.data.loading import load_csvs
from trope_atlas.ui import browse, home
from trope_atlas.ui.catalog import build_catalog
from trope_atlas.ui.result_table import ordered_rows, page_slice
from trope_atlas.ui.workspace import Workspace


def trope_id(app, name):
    return app.session_state["d1_synthetic_dataset"].stable_trope_id(name)


def test_sort_full_results_before_page_and_keep_unknown_last():
    rows = [(4, None), (3, 10.01), (2, 9.9), (1, 10.01), (0, 10.001)]
    cols = [("value", lambda row: row[1], True)]
    pages = {"test": 2}
    for descending, expected in ((True, [1, 3, 0, 2, 4]), (False, [2, 0, 1, 3, 4])):
        ordered = ordered_rows(rows, cols, lambda row: row[0], ("value", descending))
        assert [row[0] for row in ordered] == expected
        page, current, count = page_slice(ordered, pages, "test", 2)
        assert [row[0] for row in page] == expected[2:4]
        assert (current, count) == (2, 3)
    assert page_slice([], pages, "test", 2) == ([], 1, 1)


def test_recommendation_rank_limit_homonyms_and_alias():
    dataset = load_csvs(DEMO_V2_FILES, media=DEMO_MEDIA)
    catalog = build_catalog(dataset)
    state = Workspace("v2")
    assert not browse.search_suggestions(catalog, state)
    for query in ("정의 중시", "Justice Driven"):
        state.query = query
        assert browse.search_suggestions(catalog, state)[0].original == "Justice Driven"
    state.query = "정"
    assert len(browse.search_suggestions(catalog, state)) == 8
    state.query = "새벽의 증언"
    works = browse.search_suggestions(catalog, state, kinds=("work",))
    assert {work.medium for work in works} == {"animated", "live"}
    assert len({work.key for work in works}) == 2
    state.query = "Han Juwon"
    assert len(browse.search_suggestions(catalog, state, kinds=("character",))) == 2
    work = next(entry for entry in catalog["work"].values() if entry.aliases)
    state.query = work.aliases[0]
    assert work in browse.search_suggestions(catalog, state, kinds=("work",))
    state.query = "zz-no-result-523"
    assert not browse.search_suggestions(catalog, state)
    assert not browse.search_suggestions(
        {"work": {}}, Workspace("v1", query="새벽의 증언")
    )


def test_applied_transfer_preserves_entire_and_and_defers_discovery():
    app = AppTest.from_file("../app.py").run()
    load(app)
    nav(app, ANALYSIS)
    names = (
        "Justice Driven",
        "Enjoyment of Combat",
        "Strict Enforcement",
        "Law Enforcer",
    )
    a, b, c, d = (trope_id(app, name) for name in names)
    app.selectbox(key="trope_a").set_value(a)
    app.selectbox(key="trope_b").set_value(b).run()
    apply(app)
    app.multiselect(key="evidence_extra").set_value([c, d]).run()
    apply(app)
    app.checkbox(key="evidence_open").check().run()
    assert app.session_state["evidence_results"]["evidence"][2].total == 107
    app.multiselect(key="evidence_extra").set_value([]).run()
    transfer = next(b for b in app.button if b.label == "유형 발견으로 조건 전달")
    transfer.click().run()
    assert app.multiselect(key="dg_transfer_tropes").value == [a, b, c, d]
    assert any(
        "마지막으로 분석을 실행하여 적용한 조건을 전달합니다." in item.value
        for item in app.caption
    )
    app.button(key="dg_transfer_cancel").click().run()
    assert app.multiselect(key="evidence_extra").value == []
    transfer.click().run()
    app.button(key="dg_transfer_confirm").click().run()
    assert app.multiselect(key="dg_manual_tropes").value == [a, b, c, d]
    assert DISCOVERY not in app.session_state["dg_workspace"].applied
    assert not app.get("plotly_chart")
    apply(app, DISCOVERY)
    assert app.session_state["dg_workspace"].applied[DISCOVERY].tropes == (a, b, c, d)
    assert app.get("plotly_chart")
    assert not app.exception


def test_applied_counts_and_evidence_change_together_on_both_pages():
    app = AppTest.from_file("../app.py", default_timeout=20).run()
    load(app)
    nav(app, ANALYSIS)
    a, b, c = (
        trope_id(app, name)
        for name in ("Justice Driven", "Strict Enforcement", "Law Enforcer")
    )

    def check(total, *, manual=False):
        assert not app.exception
        headings = [s.value for s in app.subheader]
        summary = f"적용한 조건에 맞는 캐릭터 {total:,}명"
        detail = "두 트로프씩 비교한 관계망" if manual else "두 트로프의 연관성"
        assert headings.index(summary) < headings.index(detail)
        key = "manual_evidence" if manual else "evidence"
        matches = app.session_state["evidence_results"][key][2]
        assert matches.total == total
        if total == 150:
            assert len({row.work_key for row in matches.items}) == 81

    app.selectbox(key="trope_a").set_value(a)
    app.selectbox(key="trope_b").set_value(b).run()
    apply(app)
    app.checkbox(key="evidence_open").check().run()
    check(226)
    app.multiselect(key="evidence_extra").set_value([c]).run()
    check(226)
    app.button(key=f"dg_{ANALYSIS}_discard").click().run()
    assert app.multiselect(key="evidence_extra").value == []
    check(226)
    app.multiselect(key="evidence_extra").set_value([c]).run()
    apply(app)
    check(150)
    assert next(m.value for m in app.metric if m.label == "동시 등장 수") == "226"
    next(b for b in app.button if b.label == "유형 발견으로 조건 전달").click().run()
    app.button(key="dg_transfer_confirm").click().run()
    assert app.multiselect(key="dg_manual_tropes").value == [a, b, c]
    apply(app, DISCOVERY)
    app.checkbox(key="dg_manual_evidence_open").check().run()
    check(150, manual=True)
    app.multiselect(key="dg_manual_tropes").set_value([a, b]).run()
    check(150, manual=True)
    apply(app, DISCOVERY)
    check(226, manual=True)


def test_light_controls_reuse_association_and_expansion(monkeypatch):
    counts = {"association": 0, "expansion": 0}
    from trope_atlas.ui import explorer

    for owner, name in ((home, "association"), (explorer, "expansion")):
        original = getattr(owner, f"analyze_{name}")

        def spy(*args, original=original, name=name, **kwargs):
            counts[name] += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(owner, f"analyze_{name}", spy)

    app = AppTest.from_file("../app.py").run()
    load(app)
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(trope_id(app, "Justice Driven"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "Enjoyment of Combat")).run()
    apply(app)
    assert counts == {"association": 1, "expansion": 1}
    app.checkbox(key="evidence_open").check().run()
    app.button(key="dg_sort_evidence_작품").click().run()
    next(
        b for b in app.button if (b.key or "").startswith("dg_row_evidence_")
    ).click().run()
    app.checkbox(key="comparison_open").check().run()
    assert counts == {"association": 1, "expansion": 1}
    candidate = next(
        button
        for button in app.button
        if (button.key or "").startswith("candidate_evidence_extra_")
    )
    before = app.session_state["evidence_results"]["evidence"][2]
    candidate.click().run()
    assert app.button(key=candidate.key).label.startswith("☑")
    assert app.session_state["evidence_results"]["evidence"][2] is before
    app.text_input(key="dg_list_search_evidence").set_value("no-match-d7").run()
    assert any(
        "검색 조건에 맞는 항목이 없습니다." in item.value for item in app.caption
    )
    assert counts == {"association": 1, "expansion": 1}
    assert not app.exception


def test_detail_cooccurrence_reuses_result_and_pages_independently(monkeypatch):
    calls = []
    original = browse.analyze_expansion

    def spy(*args, **kwargs):
        calls.append(args[1])
        return original(*args, **kwargs)

    monkeypatch.setattr(browse, "analyze_expansion", spy)
    app = AppTest.from_file("../app.py").run()
    load(app)
    search(app, "강경한 집행")
    key = trope_id(app, "Strict Enforcement")
    next(button for button in app.button if button.label == "강경한 집행").click().run()
    checkbox = f"dg_cooccurring_{key}"
    app.checkbox(key=checkbox).check().run()
    app.checkbox(key=checkbox).uncheck().run()
    app.checkbox(key=checkbox).check().run()
    app.session_state[f"dg_detail_tabs_trope_{key}"] = "관련 데이터"
    app.run()
    assert not any(item.key == checkbox for item in app.checkbox)
    for group, number in (("works", 2), ("chars", 3)):
        app.button(key=f"dg_page_{group}_{key}_top_{number}").click().run()
    state = app.session_state["dg_workspace"]
    assert state.tabs[f"works_{key}"] == 2
    assert state.tabs[f"chars_{key}"] == 3
    assert calls == [(key,)]
    assert not app.exception
