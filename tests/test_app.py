import re
from pathlib import Path

import pytest
from app_actions import (
    ANALYSIS,
    apply,
    auto_discovery,
    click_text,
    load,
    nav,
    reload,
    search,
)
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.data import load_csvs
from trope_atlas.ui import discovery, home

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
DASHBOARD_LABELS = {"전체 캐릭터 ID", "고유 작품", "고유 트로프", "고유 매핑"}


def dashboard_metrics(app: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in app.metric if m.label in DASHBOARD_LABELS}


def association_metrics(app: AppTest) -> dict[str, str]:
    metrics = {m.label: m.value for m in app.metric if m.label not in DASHBOARD_LABELS}
    for caption in app.caption:
        metrics.update(
            re.findall(
                r"(분석 범위 캐릭터 수|트로프 [AB] 빈도) ([\d,]+)명", caption.value
            )
        )
    return metrics


def trope_id(app: AppTest, name: str) -> str:
    return app.session_state["d1_synthetic_dataset"].stable_trope_id(name)


def test_home_renders() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert app.title[0].value == "분석할 데이터를 선택해 주세요"
    assert app.radio[0].value == "Trope Atlas 가상 캐릭터 시연"
    assert not app.metric
    assert "데이터 확인" in app.info[0].value


def test_home_loads_example() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)

    assert not app.exception
    assert dashboard_metrics(app) == {
        "전체 캐릭터 ID": "2",
        "고유 작품": "2",
        "고유 트로프": "2",
        "고유 매핑": "3",
    }
    assert "원본 행 3개 · 중복 제거 0개" in {c.value for c in app.caption}
    assert app.dataframe[0].value.to_dict("records") == [
        {
            "매체": "미확인",
            "원본 행": 3,
            "캐릭터": 2,
            "작품": 2,
            "트로프": 2,
            "고유 매핑": 3,
        }
    ]
    assert len(app.get("vega_lite_chart")) == 1


def test_discovery_applies_pair_and_invalidates_results(tmp_path, monkeypatch) -> None:
    animated = tmp_path / "char_features_animated.csv"
    live = tmp_path / "char_features_live.csv"
    header = "feature,char_id,work,char_name\n"
    animated.write_text(
        header + "A,1,W,One\nB,1,W,One\nC,1,W,One\nA,2,W,Two\nB,2,W,Two\n",
        encoding="utf-8",
    )
    live.write_text(header + "A,3,X,Three\n", encoding="utf-8")
    register_synthetic(monkeypatch, animated)
    register_synthetic(monkeypatch, live)
    monkeypatch.setattr(
        home, "_load_dataset", lambda source: load_csvs([animated, live])
    )
    analyze = discovery.analyze_candidates
    calls = []

    def track(dataset, **kwargs):
        calls.append(kwargs)
        return analyze(dataset, **kwargs)

    monkeypatch.setattr(discovery, "analyze_candidates", track)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    auto_discovery(app)
    assert not calls
    app.selectbox(key="dg_candidate_size").set_value(2)
    app.number_input(key="dg_candidate_minimum").set_value(1)
    app.number_input(key="dg_candidate_works").set_value(1)
    app.number_input(key="dg_minimum_lift").set_value(0).run()
    app.number_input(key="discovery_support").set_value(20.0).run()
    app.button(key="discovery_run").click().run()

    def rows():
        return [
            b
            for b in app.button
            if (b.key or "").startswith("dg_row_automatic_relationship_")
        ]

    assert len(rows()) == 3
    assert not app.exception
    assert calls[0]["settings"].min_support == 0.2
    assert len(app.get("plotly_chart")) == 1
    assert app.number_input(key="discovery_graph_limit").value == 3
    rows()[0].click().run()
    app.button(key="dg_apply_automatic_relationship").click().run()
    assert app.multiselect(key="dg_transfer_tropes").value == sorted(
        (trope_id(app, "A"), trope_id(app, "B"))
    )
    app.button(key="dg_transfer_cancel").click().run()
    assert len(app.get("plotly_chart")) == 1
    rows()[2].click().run()
    chosen = next(row.key for row in rows() if row.label.startswith("☑"))
    app.number_input(key="discovery_graph_limit").set_value(2).run()
    assert app.button(key=chosen).label.startswith("☑")
    assert any("1개 생략" in item.value for item in app.caption)
    app.button(key="dg_sort_automatic_relationship_캐릭터 수").click().run()
    assert app.button(key=chosen).label.startswith("☑")
    app.radio(key="discovery_graph_metric").set_value("Lift").run()
    assert len(calls) == 1

    work = app.session_state["d1_synthetic_dataset"].resolve_work("W")
    app.multiselect(key="dg_automatic_discovery_works").set_value([work]).run()
    assert len(app.get("plotly_chart")) == 1
    assert len(calls) == 1
    app.button(key="discovery_run").click().run()
    assert len(calls) == 2
    rows()[0].click().run()
    app.button(key="dg_apply_automatic_relationship").click().run()
    assert app.multiselect(key="dg_transfer_works").value == [work]
    app.checkbox(key="dg_transfer_include_works").uncheck()
    app.button(key="dg_transfer_confirm").click().run()
    assert not app.exception
    assert {app.selectbox(key="trope_a").value, app.selectbox(key="trope_b").value} == {
        trope_id(app, "A"),
        trope_id(app, "B"),
    }
    assert association_metrics(app)["동시 등장 수"] == "2"
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "3"


def test_home_analyzes_pair_across_reruns(monkeypatch) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)

    nav(app, ANALYSIS)

    def unexpected_reload(source):
        raise AssertionError(f"Unexpected reload of {source}")

    monkeypatch.setattr(home, "_load_dataset", unexpected_reload)
    monkeypatch.setattr(home, "summarize_dataset", unexpected_reload)
    app.selectbox(key="trope_a").set_value(trope_id(app, "Secret Identity")).run()
    app.selectbox(key="trope_b").set_value(trope_id(app, "Secret Identity")).run()
    assert not association_metrics(app)
    apply(app)
    assert any("서로 다른" in item.value for item in app.info)
    app.selectbox(key="trope_b").set_value(trope_id(app, "Reluctant Hero")).run()
    apply(app)
    app.run()

    assert not app.exception
    assert association_metrics(app) == {
        "분석 범위 캐릭터 수": "2",
        "트로프 A 빈도": "2",
        "트로프 B 빈도": "1",
        "동시 등장 수": "1",
        "기대 등장 수": "1",
        "등장 비율": "50.00%",
        "연관성(lift)": "1",
        "조건부 등장 비율 (A → B)": "50.00%",
        "조건부 등장 비율 (B → A)": "100.00%",
    }


def test_home_retains_pair_on_reload_and_clears_when_switching_sources(
    monkeypatch,
) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(trope_id(app, "Secret Identity"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "Reluctant Hero"))
    apply(app)
    assert association_metrics(app)

    reload(app)
    assert app.selectbox(key="trope_a").value == trope_id(app, "Secret Identity")
    assert association_metrics(app)
    app.selectbox(key="trope_a").set_value(trope_id(app, "Secret Identity")).run()

    nav(app, "데이터 관리")
    app.radio(key="dg_source").set_value("로컬 ALOHA").run()
    assert not app.selectbox
    assert not app.metric
    app.radio[0].set_value("합성 예제").run()
    assert not app.metric
    assert not app.selectbox
    load(app)
    nav(app, ANALYSIS)
    assert all(select.value is None for select in app.selectbox)

    def failed_reload(source):
        raise home.DataLoadError(f"Cannot load {source}")

    monkeypatch.setattr(home, "_load_dataset", failed_reload)
    reload(app)
    assert app.error
    assert not app.selectbox
    app.run()
    assert not app.exception
    assert app.error
    assert not app.metric


def test_home_handles_empty_dataset(tmp_path, monkeypatch) -> None:
    example = tmp_path / "examples" / "characters.csv"
    example.parent.mkdir()
    example.write_text("feature,char_id,work,char_name\n", encoding="utf-8")
    register_synthetic(monkeypatch, example)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    assert not app.exception
    assert not app.selectbox
    assert dashboard_metrics(app) == dict.fromkeys(DASHBOARD_LABELS, "0")
    assert not app.get("vega_lite_chart")
    assert "분석할 캐릭터가 없습니다" in app.info[0].value


def test_analysis_filters_across_reruns(tmp_path, monkeypatch) -> None:
    animated = tmp_path / "char_features_animated.csv"
    live = tmp_path / "char_features_live.csv"
    header = "feature,char_id,work,char_name\n"
    animated.write_text(header + "A,1,Shared,Alex\nB,1,Shared,Alex\n", encoding="utf-8")
    live.write_text(header + "A,2,Shared,Alex\nB,3,Live Only,Alex\n", encoding="utf-8")
    register_synthetic(monkeypatch, animated)
    register_synthetic(monkeypatch, live)
    dataset = load_csvs([animated, live])
    monkeypatch.setattr(home, "_load_dataset", lambda source: dataset)

    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    animated_shared = dataset.resolve_work("Shared", medium="animated")
    live_shared = dataset.resolve_work("Shared", medium="live")
    live_only = dataset.resolve_work("Live Only")
    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value(
        [animated_shared, live_shared, live_only]
    ).run()
    assert not association_metrics(app)
    apply(app)
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "3"
    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("animated").run()
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").value == [animated_shared]
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "3"
    assert any("편집 중인 조건" in item.value for item in app.caption)
    app.button(key=f"dg_{ANALYSIS}_discard").click().run()
    assert app.radio(key=f"dg_{ANALYSIS}_medium").value is None
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").value == [
        animated_shared,
        live_shared,
        live_only,
    ]
    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("animated").run()
    apply(app)
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "1"
    assert association_metrics(app)["등장 비율"] == "100.00%"
    metrics = association_metrics(app)
    app.number_input(key=f"dg_{ANALYSIS}_minimum").set_value(2).run()
    apply(app)
    assert association_metrics(app) == metrics
    assert any("추가 후보가 없습니다" in entry.value for entry in app.info)
    nav(app, "통합 검색")
    search(app, "Alex", "캐릭터")
    assert "전체 일치 3개" in [entry.value for entry in app.caption]
    nav(app, ANALYSIS)
    assert association_metrics(app) == metrics
    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("live").run()
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").value == []
    apply(app)
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "2"
    assert association_metrics(app)["동시 등장 수"] == "0"
    assert association_metrics(app)["연관성(lift)"] == "0"
    click_text(app, "초기화")
    apply(app)
    assert app.radio(key=f"dg_{ANALYSIS}_medium").value is None
    assert app.number_input(key=f"dg_{ANALYSIS}_minimum").value == 5
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "3"

    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("live").run()
    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value([live_only]).run()
    register_synthetic(monkeypatch, animated)
    monkeypatch.setattr(home, "_load_dataset", lambda source: load_csvs([animated]))
    reload(app)
    nav(app, ANALYSIS)
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").options == [
        "애니메이션 · Shared"
    ]
    assert app.multiselect(key=f"dg_{ANALYSIS}_works").value == []
    assert app.selectbox(key="trope_a").value is None
    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("live").run()
    apply(app)
    assert "현재 분석 범위에 해당하는 캐릭터가 없습니다." in [i.value for i in app.info]


def test_home_blocks_local_data_without_loading(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    monkeypatch.setattr(
        home,
        "_load_dataset",
        lambda _source: pytest.fail("Blocked source reached the loader"),
    )
    nav(app, "데이터 관리")
    app.radio(key="dg_source").set_value("로컬 ALOHA").run()
    assert app.button(key="dg_load").disabled
    assert not app.exception
    assert not app.metric
    assert any("SOURCE_PERMISSION_BLOCKED" in item.value for item in app.info)


def test_non_synthetic_entry_point_is_blocked() -> None:
    with pytest.raises(home.DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        home._load_dataset("로컬 ALOHA")


def test_explorer_search_detail_and_reset(tmp_path, monkeypatch) -> None:
    example = tmp_path / "examples" / "characters.csv"
    example.parent.mkdir()
    example.write_text(
        "feature,char_id,work,char_name\n"
        "Hero [A]+,1,Arc,Alex\n"
        "Hero [A]+,2,Arc II,Alex\n",
        encoding="utf-8",
    )
    register_synthetic(monkeypatch, example)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    app = AppTest.from_file(str(APP_PATH)).run()
    assert not app.text_input
    app.radio[0].set_value("합성 예제").run()
    load(app)
    search(app, "LE", "캐릭터")
    assert "전체 일치 2개" in [item.value for item in app.caption]
    assert any("Arc II" in item.value for item in app.markdown)
    next(
        button for button in app.button if button.label.startswith("Alex · Arc II")
    ).click().run()
    assert "Alex" in [heading.value for heading in app.header]
    assert any("Hero [A]+" == button.label for button in app.button)
    app.button(key="dg_detail_back").click().run()
    assert app.text_input(key="dg_search").value == "LE"
    assert any("Arc II" in item.value for item in app.markdown)
    app.segmented_control(key="dg_kind").set_value("작품").run()
    assert "해당하는 항목이 없습니다" in [item.value for item in app.info]
    search(app, "arc", "작품")
    assert "전체 일치 2개" in [item.value for item in app.caption]
    search(app, "[a]+", "트로프")
    assert any("캐릭터 2명" in item.value for item in app.markdown)
    click_text(app, "+ 선택")
    assert app.session_state["dg_workspace"].selected == (trope_id(app, "Hero [A]+"),)
    assert app.segmented_control(key="dg_kind").value == "트로프"
    next(
        button for button in app.button if button.label.startswith("Hero [A]+ ·")
    ).click().run()
    app.session_state[f"dg_detail_tabs_trope_{trope_id(app, 'Hero [A]+')}"] = (
        "관련 데이터"
    )
    app.run()
    assert any("Arc II" in b.label for b in app.button)
    nav(app, "데이터 관리")
    app.radio(key="dg_source").set_value("로컬 ALOHA").run()
    assert not app.text_input
    app.radio(key="dg_source").set_value("합성 예제").run()
    load(app)
    assert app.text_input(key="dg_search").value == ""


def test_explorer_paginates_results_and_details(tmp_path, monkeypatch) -> None:
    example = tmp_path / "examples" / "characters.csv"
    example.parent.mkdir()
    example.write_text(
        "feature,char_id,work,char_name\n"
        + "".join(f"Common,{i:03},Shared,Character {i:03}\n" for i in range(105)),
        encoding="utf-8",
    )
    register_synthetic(monkeypatch, example)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    search(app, "character", "캐릭터")
    assert "전체 일치 105개" in [c.value for c in app.caption]
    buttons = [button for button in app.button if button.label.startswith("Character ")]
    assert len(buttons) == 10
    app.button(key="dg_page_browse_character_bottom_2").click().run()
    assert app.button(key="dg_page_browse_character_top_2").proto.type == "primary"
    assert any(button.label.startswith("Character 010") for button in app.button)
    assert all(not button.label.startswith("Character 000") for button in app.button)
    next(
        button for button in app.button if button.label.startswith("Character 010")
    ).click().run()
    app.button(key="dg_detail_back").click().run()
    assert app.button(key="dg_page_browse_character_bottom_2").proto.type == "primary"
    search(app, "common", "트로프")
    next(
        button for button in app.button if button.label.startswith("Common ·")
    ).click().run()

    app.session_state[f"dg_detail_tabs_trope_{trope_id(app, 'Common')}"] = "관련 데이터"
    app.run()

    def detail_page(number):
        return next(
            item
            for item in app.button
            if item.key
            and item.key.startswith("dg_page_chars")
            and item.key.endswith(f"_bottom_{number}")
        )

    assert sum(button.label.startswith("Character ") for button in app.button) == 12
    for _ in range(7):
        detail_page("›").click().run()
    detail_page(9).click().run()
    assert (
        next(
            item
            for item in app.button
            if item.key
            and item.key.startswith("dg_page_chars")
            and item.key.endswith("_top_9")
        ).proto.type
        == "primary"
    )
    assert sum(button.label.startswith("Character ") for button in app.button) == 9
    assert any(button.label.startswith("Character 104") for button in app.button)


def test_association_evidence_flow(tmp_path, monkeypatch) -> None:
    animated = tmp_path / "char_features_animated.csv"
    header = "feature,char_id,work,char_name\n"
    animated.write_text(
        header
        + "".join(
            f"{trope},{i:03},Shared,Alex\n"
            for i in reversed(range(105))
            for trope in "AB"
        )
        + "C,104,Shared,Alex\nD,104,Shared,Alex\n",
        encoding="utf-8",
    )
    live = tmp_path / "char_features_live.csv"
    live.write_text(header + "A,live,Other,Alex\nB,live,Other,Alex\n", encoding="utf-8")
    register_synthetic(monkeypatch, animated)
    register_synthetic(monkeypatch, live)
    monkeypatch.setattr(
        home, "_load_dataset", lambda source: load_csvs([animated, live])
    )

    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    apply(app)
    assert association_metrics(app)["동시 등장 수"] == "106"
    app.checkbox(key="evidence_open").check().run()
    assert "해당 캐릭터 전체 일치 106명" in [c.value for c in app.caption]

    def rows():
        return [b for b in app.button if (b.key or "").startswith("dg_row_evidence_")]

    def select(char_id):
        key = app.session_state["d1_synthetic_dataset"].characters[char_id].internal_id
        app.button(key=f"dg_row_evidence_{key}").click().run()

    def chosen():
        return app.session_state["evidence_selection"].get("evidence")

    assert len(rows()) == 100
    assert rows()[0].label.startswith("☐ Alex")
    select("000")
    first = chosen()
    app.button(key="dg_page_evidence_top_2").click().run()
    assert chosen() == first
    assert len(rows()) == 6
    select("104")
    last = chosen()
    assert app.dataframe[-1].value["트로프"].tolist() == list("ABCD")
    app.button(key="dg_sort_evidence_작품").click().run()
    assert chosen() == last
    assert app.button(key="dg_page_evidence_top_1").proto.type == "primary"

    app.multiselect(key="evidence_extra").set_value([trope_id(app, "C")]).run()
    apply(app)
    assert association_metrics(app)["동시 등장 수"] == "106"
    assert len(rows()) == 1
    assert chosen() == last
    app.number_input(key=f"dg_{ANALYSIS}_minimum").set_value(2).run()
    apply(app)
    assert chosen() == last
    assert any("선택 조합은 최소" in info.value for info in app.info)
    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("live").run()
    apply(app)
    assert "해당 캐릭터 전체 일치 0명" in [c.value for c in app.caption]
    app.radio(key=f"dg_{ANALYSIS}_medium").set_value("animated").run()
    apply(app)
    assert chosen() is None

    app.multiselect(key="evidence_extra").set_value([]).run()
    apply(app)
    assert app.session_state["evidence_pages"]["evidence"] == 1
    select("000")
    app.selectbox(key="trope_b").set_value(trope_id(app, "C")).run()
    apply(app)
    assert chosen() is None
    assert len(rows()) == 1

    select("104")
    reload(app)
    assert app.selectbox(key="trope_a").value == trope_id(app, "A")
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    apply(app)
    assert not app.checkbox(key="evidence_open").value
    app.checkbox(key="evidence_open").check().run()
    assert app.multiselect(key="evidence_extra").value == []
    assert app.session_state["evidence_pages"]["evidence"] == 1
    assert chosen() is None
    assert not app.exception


def test_expansion_candidates_across_reruns(tmp_path, monkeypatch):
    source = tmp_path / "char_features_animated.csv"
    source.write_text(
        "feature,char_id,work,char_name\n"
        + "".join(f"{trope},1,One,Alex\n" for trope in ["A", "B", "C", "D"])
        + "A,2,Two,Bea\nB,2,Two,Bea\n"
        + "".join(f"Extra {i:02},2,Two,Bea\n" for i in range(51)),
        encoding="utf-8",
    )
    register_synthetic(monkeypatch, source)
    dataset = load_csvs([source])
    monkeypatch.setattr(home, "_load_dataset", lambda source: dataset)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    apply(app)
    assert app.number_input(key=f"dg_{ANALYSIS}_minimum").value == 5
    assert not any(
        (b.key or "").startswith("candidate_evidence_extra_") for b in app.button
    )
    assert association_metrics(app)["동시 등장 수"] == "2"
    app.number_input(key=f"dg_{ANALYSIS}_minimum").set_value(1).run()
    apply(app)
    assert (
        len(
            [
                b
                for b in app.button
                if (b.key or "").startswith("candidate_evidence_extra_")
            ]
        )
        == 50
    )
    confidence = next(
        b
        for b in app.button
        if (b.key or "").startswith("dg_sort_candidates_evidence_extra_")
        and "조건부" in b.label
    )
    confidence.click().run()
    assert app.button(key=confidence.key).label.endswith("▼")
    app.button(key=f"candidate_evidence_extra_{trope_id(app, 'C')}").click().run()
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "C")]
    assert app.button(
        key=f"candidate_evidence_extra_{trope_id(app, 'C')}"
    ).label.startswith("☑")
    app.button(key="dg_page_candidates_evidence_extra_bottom_2").click().run()
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "C")]
    app.button(key="dg_page_candidates_evidence_extra_top_1").click().run()
    app.multiselect(key="evidence_extra").set_value([]).run()
    assert app.button(
        key=f"candidate_evidence_extra_{trope_id(app, 'C')}"
    ).label.startswith("☐")
    app.button(key=f"candidate_evidence_extra_{trope_id(app, 'C')}").click().run()
    assert (
        len(
            [
                b
                for b in app.button
                if (b.key or "").startswith("candidate_evidence_extra_")
            ]
        )
        == 50
    )
    apply(app)
    assert [
        b.label
        for b in app.button
        if (b.key or "").startswith("candidate_evidence_extra_")
    ] == ["☐  D"]

    app.checkbox(key="evidence_open").check().run()
    captions = {caption.value for caption in app.caption}
    assert {"확장 조합 일치 캐릭터 1명", "해당 캐릭터 전체 일치 1명"} <= captions
    app.checkbox(key="evidence_open").uncheck().run()
    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value(
        [dataset.resolve_work("Two")]
    ).run()
    apply(app)
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "C")]
    assert "확장 조합 일치 캐릭터 0명" in {c.value for c in app.caption}
    app.multiselect(key="evidence_extra").set_value([]).run()
    apply(app)
    assert "확장 조합 일치 캐릭터 1명" in {c.value for c in app.caption}

    app.multiselect(key=f"dg_{ANALYSIS}_works").set_value([]).run()
    apply(app)
    app.multiselect(key="evidence_extra").set_value([trope_id(app, "D")]).run()
    apply(app)
    app.selectbox(key="trope_b").set_value(trope_id(app, "C")).run()
    apply(app)
    assert app.multiselect(key="evidence_extra").value == []
    assert app.button(key=confidence.key).label.endswith("▼")
    app.multiselect(key="evidence_extra").set_value([trope_id(app, "D")]).run()
    apply(app)
    reload(app)
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "D")]
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    apply(app)
    assert app.multiselect(key="evidence_extra").value == []
    assert not app.exception


def test_multisource_trope_ids_end_to_end(tmp_path, monkeypatch):
    header = "feature,char_id,work,char_name\n"
    first = tmp_path / "first.csv"
    first.write_text(
        header + "Shared,1,Peak,Mira\nOnly A,1,Peak,Mira\nExtra,1,Peak,Mira\n",
        encoding="utf-8",
    )
    second = tmp_path / "second.csv"
    second.write_text(
        header + "Shared,2,Vale,Niko\nOnly B,2,Vale,Niko\n", encoding="utf-8"
    )
    register_synthetic(monkeypatch, first, source_id="synthetic:first")
    register_synthetic(monkeypatch, second, source_id="synthetic:second")
    dataset = load_csvs([first, second], media=["animated", "live"])
    monkeypatch.setattr(home, "_load_dataset", lambda _: dataset)
    first_id = dataset.trope_ids["synthetic:first", "Shared"]
    second_id = dataset.trope_ids["synthetic:second", "Shared"]

    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    load(app)
    nav(app, ANALYSIS)
    assert {"Shared [synthetic:first]", "Shared [synthetic:second]"} <= set(
        app.selectbox(key="trope_a").options
    )
    app.selectbox(key="trope_a").set_value(first_id)
    app.selectbox(key="trope_b").set_value(second_id).run()
    apply(app)
    assert association_metrics(app)["트로프 A 빈도"] == "1"
    assert association_metrics(app)["트로프 B 빈도"] == "1"
    assert association_metrics(app)["동시 등장 수"] == "0"
    app.checkbox(key="comparison_open").check().run()
    comparison = next(frame.value for frame in app.table if "n(A,B)" in frame.value)
    assert comparison["n(A)"].iloc[:2].tolist() == [1, 0]
    assert comparison["n(B)"].iloc[:2].tolist() == [0, 1]
    app.checkbox(key="comparison_open").uncheck().run()

    app.selectbox(key="trope_b").set_value(trope_id(app, "Only A")).run()
    apply(app)
    app.number_input(key=f"dg_{ANALYSIS}_minimum").set_value(1).run()
    apply(app)
    app.button(key=f"candidate_evidence_extra_{trope_id(app, 'Extra')}").click().run()
    apply(app)
    app.checkbox(key="evidence_open").check().run()
    assert association_metrics(app)["동시 등장 수"] == "1"
    assert "해당 캐릭터 전체 일치 1명" in [caption.value for caption in app.caption]
    assert any(
        "Mira" in b.label and (b.key or "").startswith("dg_row_evidence_")
        for b in app.button
    )
    reload(app)
    assert app.selectbox(key="trope_a").value == first_id
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "Extra")]

    auto_discovery(app)
    app.selectbox(key="dg_candidate_size").set_value(2)
    app.number_input(key="dg_candidate_minimum").set_value(1)
    app.number_input(key="dg_candidate_works").set_value(1)
    app.number_input(key="dg_minimum_lift").set_value(0).run()
    app.button(key="discovery_run").click().run()
    next(
        b
        for b in app.button
        if (b.key or "").startswith("dg_row_automatic_relationship_")
        and "Shared [synthetic:second]" in b.label
    ).click().run()
    app.button(key="dg_apply_automatic_relationship").click().run()
    app.button(key="dg_transfer_confirm").click().run()
    assert second_id in (
        app.selectbox(key="trope_a").value,
        app.selectbox(key="trope_b").value,
    )
    assert association_metrics(app)["동시 등장 수"] == "1"
    app.selectbox(key="trope_a").set_value(first_id)
    app.selectbox(key="trope_b").set_value(second_id).run()
    apply(app)
    dataset = load_csvs([first], media=["animated"])
    reload(app)
    assert app.selectbox(key="trope_a").value is None
    assert app.selectbox(key="trope_b").value is None
    assert not association_metrics(app)
    assert not app.exception
