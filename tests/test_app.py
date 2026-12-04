from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.data import load_csvs
from trope_atlas.ui import discovery, home

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
DASHBOARD_LABELS = {"전체 캐릭터 ID", "고유 작품", "고유 트로프", "고유 매핑"}


def dashboard_metrics(app: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in app.metric if m.label in DASHBOARD_LABELS}


def association_metrics(app: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in app.metric if m.label not in DASHBOARD_LABELS}


def trope_id(app: AppTest, name: str) -> str:
    return app.session_state["d1_synthetic_dataset"].stable_trope_id(name)


def test_home_renders() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert app.title[0].value == "Trope Atlas"
    assert app.radio[0].value == "소금유리 연대기 시연"
    assert not app.metric
    assert "데이터 확인" in app.info[0].value


def test_home_loads_example() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()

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
            "매체": "unknown",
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
    analyze = discovery.analyze_frequent_pairs
    calls = []

    def track(dataset, **kwargs):
        calls.append(kwargs)
        return analyze(dataset, **kwargs)

    monkeypatch.setattr(discovery, "analyze_frequent_pairs", track)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()
    assert app.selectbox(key="trope_a").value is None
    assert app.selectbox(key="trope_b").value is None
    assert not calls

    app.number_input(key="discovery_support").set_value(20.0).run()
    app.button(key="discovery_run").click().run()
    assert app.dataframe[-1].value["Count"].tolist() == [2, 1, 1]
    assert calls[0]["min_support"] == 0.2
    assert len(app.get("plotly_chart")) == 1
    assert app.number_input(key="discovery_graph_limit").value == 3
    app.selectbox(key="discovery_pair").set_value(0).run()
    next(b for b in app.button if b.label == "연관성 분석에 적용").click().run()
    assert app.selectbox(key="trope_a").value == trope_id(app, "A")
    assert app.selectbox(key="trope_b").value == trope_id(app, "B")
    assert association_metrics(app)["동시 등장 수"] == "2"
    assert app.multiselect(key="evidence_extra").options == ["C"]
    app.multiselect(key="evidence_extra").set_value([trope_id(app, "C")]).run()
    app.checkbox(key="evidence_open").check().run()
    assert any("근거 캐릭터 전체 일치 1명" in c.value for c in app.caption)
    app.selectbox(key="discovery_graph_pair").set_value(2).run()
    app.number_input(key="discovery_graph_limit").set_value(2).run()
    assert app.selectbox(key="discovery_graph_pair").value is None
    assert len(app.selectbox(key="discovery_graph_pair").options) == 2
    app.radio(key="discovery_graph_metric").set_value("Lift").run()
    app.selectbox(key="discovery_graph_pair").set_value(1).run()
    app.button(key="discovery_graph_pair_apply").click().run()
    assert app.selectbox(key="trope_b").value == trope_id(app, "C")
    assert association_metrics(app)["동시 등장 수"] == "1"
    assert app.multiselect(key="evidence_extra").value == []
    assert not app.checkbox(key="evidence_open").value
    app.checkbox(key="evidence_open").check().run()
    assert "근거 캐릭터 전체 일치 1명" in {c.value for c in app.caption}
    assert len(calls) == 1

    app.multiselect(key="analysis_works").set_value(
        [app.session_state["d1_synthetic_dataset"].resolve_work("X")]
    ).run()
    assert not any(s.key == "discovery_pair" for s in app.selectbox)
    assert not app.get("plotly_chart")
    app.button(key="discovery_run").click().run()
    assert any("조건에 해당하는 트로프 조합이 없습니다" in i.value for i in app.info)
    app.radio(key="analysis_medium").set_value("animated").run()
    assert any("버튼을 눌러 계산" in c.value for c in app.caption)
    app.button(key="discovery_run").click().run()
    assert app.selectbox(key="discovery_pair").options
    assert app.selectbox(key="discovery_graph_pair").value is None
    app.button[0].click().run()
    assert not any(s.key == "discovery_pair" for s in app.selectbox)
    assert not app.get("plotly_chart")
    app.button(key="discovery_run").click().run()
    app.radio[0].set_value("로컬 ALOHA").run()
    assert not app.selectbox
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()
    assert not any(s.key == "discovery_pair" for s in app.selectbox)
    assert len(calls) == 4
    assert not app.exception


def test_home_analyzes_pair_across_reruns(monkeypatch) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()

    def unexpected_reload(source):
        raise AssertionError(f"Unexpected reload of {source}")

    monkeypatch.setattr(home, "_load_dataset", unexpected_reload)
    monkeypatch.setattr(home, "summarize_dataset", unexpected_reload)
    app.selectbox(key="trope_a").set_value(trope_id(app, "Secret Identity")).run()
    app.selectbox(key="trope_b").set_value(trope_id(app, "Secret Identity")).run()
    assert not association_metrics(app)
    assert "서로 다른" in app.info[0].value
    app.selectbox(key="trope_b").set_value(trope_id(app, "Reluctant Hero")).run()
    app.run()

    assert not app.exception
    assert association_metrics(app) == {
        "분석 범위 캐릭터 수": "2",
        "트로프 A 빈도": "2",
        "트로프 B 빈도": "1",
        "동시 등장 수": "1",
        "기대 동시 등장 횟수": "1",
        "Support": "50.00%",
        "Lift": "1",
        "Confidence (A → B)": "50.00%",
        "Confidence (B → A)": "100.00%",
    }


def test_home_retains_pair_on_reload_and_clears_when_switching_sources(
    monkeypatch,
) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()
    app.selectbox(key="trope_a").set_value(trope_id(app, "Secret Identity"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "Reluctant Hero"))
    app.run()
    assert association_metrics(app)

    app.button[0].click().run()
    assert app.selectbox(key="trope_a").value == trope_id(app, "Secret Identity")
    assert association_metrics(app)
    assert dashboard_metrics(app)
    app.selectbox(key="trope_a").set_value(trope_id(app, "Secret Identity")).run()

    app.radio[0].set_value("로컬 ALOHA").run()
    assert not app.selectbox
    assert not app.metric
    app.radio[0].set_value("합성 예제").run()
    assert not app.metric
    assert not app.selectbox
    app.button[0].click().run()
    assert all(select.value is None for select in app.selectbox)

    def failed_reload(source):
        raise home.DataLoadError(f"Cannot load {source}")

    monkeypatch.setattr(home, "_load_dataset", failed_reload)
    app.button[0].click().run()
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
    app.button[0].click().run()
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
    app.button[0].click().run()
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B"))
    animated_shared = dataset.resolve_work("Shared", medium="animated")
    live_shared = dataset.resolve_work("Shared", medium="live")
    live_only = dataset.resolve_work("Live Only")
    app.multiselect(key="analysis_works").set_value(
        [animated_shared, live_shared, live_only]
    ).run()
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "3"
    app.radio(key="analysis_medium").set_value("animated").run()
    assert not app.exception
    assert app.multiselect(key="analysis_works").value == [animated_shared]
    assert dashboard_metrics(app)["전체 캐릭터 ID"] == "3"
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "1"
    assert association_metrics(app)["Support"] == "100.00%"
    metrics = association_metrics(app)

    app.number_input(key="analysis_min_cooccurrence").set_value(2).run()
    assert association_metrics(app) == metrics
    assert any("2건 미만" in entry.value for entry in app.info)
    app.text_input(key="explorer_query").set_value("Alex").run()
    assert set(app.dataframe[-1].value["ID"]) == {"1", "2", "3"}

    app.radio(key="analysis_medium").set_value("live").run()
    assert app.multiselect(key="analysis_works").value == []
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "2"
    assert association_metrics(app)["동시 등장 수"] == "0"
    assert association_metrics(app)["Lift"] == "0"

    next(
        button for button in app.button if button.label == "분석 필터 초기화"
    ).click().run()
    assert app.radio(key="analysis_medium").value is None
    assert app.multiselect(key="analysis_works").value == []
    assert app.number_input(key="analysis_min_cooccurrence").value == 1
    assert association_metrics(app)["분석 범위 캐릭터 수"] == "3"
    assert app.selectbox(key="trope_a").value == trope_id(app, "A")

    app.radio(key="analysis_medium").set_value("live").run()
    app.multiselect(key="analysis_works").set_value([live_only]).run()
    app.number_input(key="analysis_min_cooccurrence").set_value(3).run()
    register_synthetic(monkeypatch, animated)
    monkeypatch.setattr(home, "_load_dataset", lambda source: load_csvs([animated]))
    app.button[0].click().run()
    assert not app.exception
    assert app.radio(key="analysis_medium").value is None
    assert app.multiselect(key="analysis_works").value == []
    assert app.multiselect(key="analysis_works").options == ["animated · Shared"]
    assert app.number_input(key="analysis_min_cooccurrence").value == 1
    assert app.selectbox(key="trope_a").value == trope_id(app, "A")
    app.radio(key="analysis_medium").set_value("live").run()
    assert "현재 분석 범위에 해당하는 캐릭터가 없습니다." in [i.value for i in app.info]


def test_home_blocks_local_data_without_loading(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()
    monkeypatch.setattr(
        home,
        "_load_dataset",
        lambda _source: pytest.fail("Blocked source reached the loader"),
    )
    app.radio[0].set_value("로컬 ALOHA").run()
    assert app.button[0].disabled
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
    app.button[0].click().run()
    assert not any("전체 일치" in c.value for c in app.caption)
    app.text_input(key="explorer_query").set_value("LE").run()
    assert app.dataframe[-1].value["ID"].tolist() == ["1", "2"]
    app.selectbox(key="explorer_selection").set_value("2").run()
    assert app.dataframe[-1].value["트로프"].tolist() == ["Hero [A]+"]

    app.radio(key="explorer_kind").set_value("작품").run()
    assert "검색 결과가 없습니다." in [info.value for info in app.info]
    app.text_input(key="explorer_query").set_value("arc").run()
    assert app.dataframe[-1].value["캐릭터 수"].tolist() == [1, 1]
    app.selectbox(key="explorer_selection").set_value("Arc").run()
    assert app.dataframe[-1].value["ID"].tolist() == ["1"]
    app.radio(key="explorer_kind").set_value("트로프").run()
    app.text_input(key="explorer_query").set_value("[a]+").run()
    assert app.dataframe[-1].value["캐릭터 수"].tolist() == [2]
    app.selectbox(key="explorer_selection").set_value(trope_id(app, "Hero [A]+")).run()
    assert app.dataframe[-1].value["작품"].tolist() == ["Arc", "Arc II"]

    app.button[0].click().run()
    assert app.radio(key="explorer_kind").value == "캐릭터"
    assert app.text_input(key="explorer_query").value == ""
    assert not app.selectbox
    app.text_input(key="explorer_query").set_value("alex").run()
    app.selectbox(key="explorer_selection").set_value("1").run()
    app.radio[0].set_value("로컬 ALOHA").run()
    assert not app.text_input
    assert not app.selectbox
    app.radio[0].set_value("합성 예제").run()
    app.button[0].click().run()
    assert app.text_input(key="explorer_query").value == ""
    assert not app.selectbox
    assert not app.exception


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
    app.button[0].click().run()
    app.text_input(key="explorer_query").set_value("character").run()
    assert "전체 일치 105개" in [c.value for c in app.caption]
    assert len(app.dataframe[-1].value) == 100
    app.selectbox(key="explorer_selection").set_value("000").run()
    app.number_input(key="explorer_result_page").set_value(2).run()
    assert app.selectbox(key="explorer_selection").value is None
    assert app.dataframe[-1].value["ID"].tolist() == ["100", "101", "102", "103", "104"]

    app.radio(key="explorer_kind").set_value("트로프").run()
    app.text_input(key="explorer_query").set_value("common").run()
    app.selectbox(key="explorer_selection").set_value(trope_id(app, "Common")).run()
    assert len(app.dataframe[-1].value) == 100
    app.number_input(key="explorer_detail_page").set_value(2).run()
    assert app.dataframe[-1].value["ID"].tolist() == ["100", "101", "102", "103", "104"]
    app.text_input(key="explorer_query").set_value("comm").run()
    assert app.selectbox(key="explorer_selection").value is None
    app.selectbox(key="explorer_selection").set_value(trope_id(app, "Common")).run()
    assert app.number_input(key="explorer_detail_page").value == 1
    assert not app.exception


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
    app.button[0].click().run()
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    assert association_metrics(app)["동시 등장 수"] == "106"
    app.checkbox(key="evidence_open").check().run()
    assert "근거 캐릭터 전체 일치 106명" in [c.value for c in app.caption]
    assert app.dataframe[-1].value["ID"].tolist() == ["live"] + [
        f"{i:03}" for i in range(99)
    ]
    app.selectbox(key="evidence_selection").set_value("000").run()
    app.number_input(key="evidence_page").set_value(2).run()
    assert app.selectbox(key="evidence_selection").value is None
    assert app.dataframe[-1].value["ID"].tolist() == [f"{i:03}" for i in range(99, 105)]
    app.selectbox(key="evidence_selection").set_value("104").run()
    assert app.dataframe[-1].value["트로프"].tolist() == list("ABCD")

    app.multiselect(key="evidence_extra").set_value([trope_id(app, "C")]).run()
    assert association_metrics(app)["동시 등장 수"] == "106"
    assert app.selectbox(key="evidence_selection").value is None
    assert app.dataframe[-1].value["ID"].tolist() == ["104"]
    app.selectbox(key="evidence_selection").set_value("104").run()
    app.number_input(key="analysis_min_cooccurrence").set_value(2).run()
    assert app.selectbox(key="evidence_selection").value == "104"
    assert any("근거 조합은 최소" in info.value for info in app.info)
    app.radio(key="analysis_medium").set_value("live").run()
    assert "근거 캐릭터 전체 일치 0명" in [c.value for c in app.caption]
    app.radio(key="analysis_medium").set_value("animated").run()
    assert app.selectbox(key="evidence_selection").value is None

    app.multiselect(key="evidence_extra").set_value([]).run()
    assert app.number_input(key="evidence_page").value == 1
    app.selectbox(key="evidence_selection").set_value("000").run()
    app.selectbox(key="trope_b").set_value(trope_id(app, "C")).run()
    assert app.selectbox(key="evidence_selection").value is None
    assert app.dataframe[-1].value["ID"].tolist() == ["104"]

    app.selectbox(key="evidence_selection").set_value("104").run()
    app.button[0].click().run()
    assert app.selectbox(key="trope_a").value == trope_id(app, "A")
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    assert not app.checkbox(key="evidence_open").value
    app.checkbox(key="evidence_open").check().run()
    assert app.multiselect(key="evidence_extra").value == []
    assert app.number_input(key="evidence_page").value == 1
    assert app.selectbox(key="evidence_selection").value is None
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
    app.button[0].click().run()
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
    assert len(app.dataframe[-1].value) == 50
    assert app.selectbox(key="expansion_sort").value == "lift"
    app.selectbox(key="expansion_sort").set_value("confidence").run()
    app.selectbox(key="expansion_candidate").set_value(trope_id(app, "C")).run()
    next(button for button in app.button if button.label == "후보 추가").click().run()
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "C")]
    assert app.dataframe[-1].value["트로프"].tolist() == ["D"]

    app.checkbox(key="evidence_open").check().run()
    captions = {caption.value for caption in app.caption}
    assert {"확장 조합 일치 캐릭터 1명", "근거 캐릭터 전체 일치 1명"} <= captions
    app.checkbox(key="evidence_open").uncheck().run()
    app.multiselect(key="analysis_works").set_value([dataset.resolve_work("Two")]).run()
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "C")]
    assert "확장 조합 일치 캐릭터 0명" in {c.value for c in app.caption}
    app.multiselect(key="evidence_extra").set_value([]).run()
    assert "확장 조합 일치 캐릭터 1명" in {c.value for c in app.caption}

    app.multiselect(key="analysis_works").set_value([]).run()
    app.multiselect(key="evidence_extra").set_value([trope_id(app, "D")]).run()
    app.selectbox(key="trope_b").set_value(trope_id(app, "C")).run()
    assert app.multiselect(key="evidence_extra").value == []
    assert app.selectbox(key="expansion_sort").value == "lift"
    app.multiselect(key="evidence_extra").set_value([trope_id(app, "D")]).run()
    app.button[0].click().run()
    app.selectbox(key="trope_a").set_value(trope_id(app, "A"))
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "D")]
    app.selectbox(key="trope_b").set_value(trope_id(app, "B")).run()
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
    app.button[0].click().run()
    assert {"Shared [synthetic:first]", "Shared [synthetic:second]"} <= set(
        app.selectbox(key="trope_a").options
    )
    app.selectbox(key="trope_a").set_value(first_id)
    app.selectbox(key="trope_b").set_value(second_id).run()
    assert association_metrics(app)["트로프 A 빈도"] == "1"
    assert association_metrics(app)["트로프 B 빈도"] == "1"
    assert association_metrics(app)["동시 등장 수"] == "0"
    app.checkbox(key="comparison_open").check().run()
    comparison = next(frame.value for frame in app.dataframe if "n(A,B)" in frame.value)
    assert comparison["n(A)"].iloc[:2].tolist() == [1, 0]
    assert comparison["n(B)"].iloc[:2].tolist() == [0, 1]
    app.checkbox(key="comparison_open").uncheck().run()

    app.selectbox(key="trope_b").set_value(trope_id(app, "Only A")).run()
    app.selectbox(key="expansion_candidate").set_value(trope_id(app, "Extra")).run()
    next(button for button in app.button if button.label == "후보 추가").click().run()
    app.checkbox(key="evidence_open").check().run()
    assert association_metrics(app)["동시 등장 수"] == "1"
    assert "근거 캐릭터 전체 일치 1명" in [caption.value for caption in app.caption]
    assert any("Mira" in str(frame.value) for frame in app.dataframe)
    app.button[0].click().run()
    assert app.selectbox(key="trope_a").value == first_id
    assert app.multiselect(key="evidence_extra").value == [trope_id(app, "Extra")]

    app.button(key="discovery_run").click().run()
    graph = app.selectbox(key="discovery_graph_pair")
    second_pair = next(
        index
        for index, name in enumerate(graph.options)
        if "Shared [synthetic:second]" in name
    )
    graph.set_value(second_pair).run()
    app.button(key="discovery_graph_pair_apply").click().run()
    assert second_id in (
        app.selectbox(key="trope_a").value,
        app.selectbox(key="trope_b").value,
    )
    assert association_metrics(app)["동시 등장 수"] == "1"
    app.selectbox(key="trope_a").set_value(first_id)
    app.selectbox(key="trope_b").set_value(second_id).run()
    dataset = load_csvs([first], media=["animated"])
    app.button[0].click().run()
    assert app.selectbox(key="trope_a").value == first_id
    assert app.selectbox(key="trope_b").value is None
    assert any("사라진 트로프 선택" in notice.value for notice in app.info)
    assert not app.exception
