from pathlib import Path

import pytest
from app_actions import DISCOVERY, apply, auto_discovery, load, nav, search
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_saved_choice_reuse_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(APP_PATH).run()
    app.radio(key="dg_source").set_value("합성 예제").run()
    app.checkbox(key="dg_remember").check()
    load(app)
    assert any(metric.value == "2" for metric in app.metric)
    new_session = AppTest.from_file(APP_PATH).run()
    next(
        button
        for button in new_session.button
        if button.label == "준비된 데이터로 시작"
    ).click().run()
    assert not new_session.exception
    assert new_session.session_state["data_source"] == "합성 예제"
    assert any(metric.value == "2" for metric in new_session.metric)
    (tmp_path / ".trope-atlas-start.json").write_text("corrupt", encoding="utf-8")
    recovery = AppTest.from_file(APP_PATH).run()
    assert any("저장된 시작 설정" in message.value for message in recovery.warning)
    load(recovery)
    assert recovery.session_state["data_source"] == "Trope Atlas 가상 캐릭터 시연"


def test_bilingual_detail_and_explicit_scope_transfer():
    app = AppTest.from_file(APP_PATH).run()
    app.radio(key="dg_source").set_value("소금유리 연대기 시연").run()
    load(app)
    search(app, "Tidal Saltglass Chronicle", "작품")
    next(
        button
        for button in app.button
        if button.label.startswith("조수 소금유리 연대기")
    ).click().run()
    assert any("가상 공개 1980년" in caption.value for caption in app.caption)
    assert any(
        "작품 내" in caption.value and "전체" in caption.value
        for caption in app.caption
    )
    next(
        button for button in app.button if button.label == "연관성 분석으로 보내기"
    ).click().run()
    assert len(app.multiselect(key="dg_transfer_works").value) == 1
    app.button(key="dg_transfer_confirm").click().run()
    assert any("분모 10명" in caption.value for caption in app.caption)
    next(
        button for button in app.button if button.label == "유형 발견으로 조건 전달"
    ).click().run()
    assert len(app.multiselect(key="dg_transfer_works").value) == 1
    app.button(key="dg_transfer_confirm").click().run()
    assert not app.exception
    assert not app.metric
    assert len(app.multiselect(key=f"dg_{DISCOVERY}_works").value) == 1
    apply(app, DISCOVERY)
    assert any("분모 10명" in caption.value for caption in app.caption)
    nav(app, "캐릭터 분포도")
    assert any(
        "GUI 미리보기 — 실제 분석 결과가 아닙니다." == item.value for item in app.info
    )


def test_preview_routes_use_disabled_controls_and_leave_analysis_state_intact():
    app = AppTest.from_file(APP_PATH).run()
    load(app)
    workspace = app.session_state["dg_workspace"]
    before = (dict(workspace.applied), workspace.selected, workspace.transfer)
    for route, charts in (
        ("캐릭터 분포도", 2),
        ("시대별 탐색", 3),
    ):
        nav(app, route)
        assert len(app.get("plotly_chart")) == charts
        assert app.selectbox
        assert all(control.disabled for control in app.selectbox)
        assert any(
            item.value == "GUI 미리보기 — 실제 분석 결과가 아닙니다."
            for item in app.info
        )
        assert (workspace.applied, workspace.selected, workspace.transfer) == before


def test_multitrope_discovery_reuses_results_and_transfers_scope(monkeypatch):
    from trope_atlas.ui import discovery

    analyze = discovery.analyze_candidates
    calls = []

    def track(*args, **kwargs):
        calls.append(kwargs)
        return analyze(*args, **kwargs)

    monkeypatch.setattr(discovery, "analyze_candidates", track)
    app = AppTest.from_file(APP_PATH).run()
    load(app)
    nav(app, DISCOVERY)
    app.segmented_control(key="dg_discovery_mode").set_value(
        "자동 유형 후보 탐색"
    ).run()
    app.radio(key="dg_automatic_discovery_medium").set_value("animated").run()
    app.selectbox(key="dg_candidate_size").set_value(4).run()
    assert not calls
    app.button(key="discovery_run").click().run()
    assert len(calls) == 1
    applied = app.session_state["discovery_result"]
    assert applied.result.population == 600
    assert applied.settings.sizes == (4,)
    assert len(applied.result.candidates) > 15

    def candidate_buttons():
        return [
            b
            for b in app.button
            if (b.key or "").startswith("dg_row_automatic_relationship_")
        ]

    assert len(candidate_buttons()) == 15
    candidate_buttons()[0].click().run()
    selection = app.session_state["dg_active_relationships"]["automatic_relationship"][
        1
    ]
    keys = selection["candidate"]
    assert len(keys) == 4
    assert any("선택된 후보 · 전체 AND" == item.value for item in app.subheader)
    app.number_input(key="discovery_graph_limit").set_value(1).run()
    assert set(keys) <= set(selection["graph"][1].nodes)
    assert len(selection["graph"][1].edges) == 1
    edge = next(
        b for b in app.button if (b.key or "").startswith("dg_row_automatic_pair_")
    )
    edge.click().run()
    assert any("선택된 개별 쌍" == item.value for item in app.subheader)
    app.button(key="dg_apply_automatic_relationship").click().run()
    assert len(app.multiselect(key="dg_transfer_tropes").value) == 2
    app.button(key="dg_transfer_cancel").click().run()
    app.button(key=edge.key).click().run()
    app.checkbox(key="dg_automatic_evidence_open").check().run()
    candidate = next(item for item in applied.result.candidates if item.tropes == keys)
    assert any(
        f"근거 캐릭터 전체 일치 {candidate.count:,}명" == item.value
        for item in app.caption
    )
    app.button(key="dg_sort_automatic_relationship_캐릭터 수").click().run()
    app.radio(key="discovery_graph_metric").set_value("Lift").run()
    app.selectbox(key="dg_candidate_size").set_value(3).run()
    assert app.session_state["discovery_result"] is applied
    app.selectbox(key="dg_candidate_size").set_value(4).run()
    app.button(key="discovery_run").click().run()
    assert len(calls) == 1
    assert selection["candidate"] == keys

    app.button(key="dg_candidate_send_manual").click().run()
    assert tuple(app.multiselect(key="dg_transfer_tropes").value) == keys
    assert app.selectbox(key="dg_transfer_medium").value == "animated"
    app.button(key="dg_transfer_confirm").click().run()
    assert tuple(app.multiselect(key="dg_manual_tropes").value) == keys
    assert app.number_input(key=f"dg_{DISCOVERY}_minimum").value == 5
    apply(app, DISCOVERY)
    assert app.session_state["dg_workspace"].applied[DISCOVERY].tropes == keys
    app.segmented_control(key="dg_discovery_mode").set_value(
        "자동 유형 후보 탐색"
    ).run()
    assert selection["candidate"] == keys
    assert len(calls) == 1
    assert not app.exception


@pytest.mark.parametrize("invalidate", ["revoke", "tamper", "seal"])
def test_automatic_results_do_not_survive_invalid_sqlite_source(
    tmp_path, monkeypatch, invalidate
):
    import sqlite3

    from trope_atlas.data import SQLiteStore
    from trope_atlas.data.local_confirmation import register_csv, revoke_csv

    source = tmp_path / "fixture.csv"
    source.write_text(
        "feature,char_id,work,char_name\nA,1,W,One\nB,1,W,One\n", encoding="utf-8"
    )
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    register_csv(source, "user:d4-fixture", confirmed=True)
    store = SQLiteStore(tmp_path)
    store.ingest_csvs([source])
    app = AppTest.from_file(APP_PATH).run()
    app.radio(key="dg_source").set_value("로컬 SQLite").run()
    load(app)
    auto_discovery(app)
    app.number_input(key="dg_candidate_minimum").set_value(1)
    app.number_input(key="dg_candidate_works").set_value(1)
    app.number_input(key="dg_minimum_lift").set_value(0).run()
    app.button(key="discovery_run").click().run()
    assert app.session_state["discovery_result"].result.matched == 1
    assert len(app.get("plotly_chart")) == 1
    if invalidate == "revoke":
        revoke_csv("user:d4-fixture")
    elif invalidate == "tamper":
        with source.open("a", encoding="utf-8") as stream:
            stream.write("C,1,W,One\n")
    else:
        with sqlite3.connect(store.path) as connection:
            connection.execute("UPDATE character SET source_name = 'Changed'")
    app.run()
    assert not app.get("plotly_chart")
    assert "discovery_result" not in app.session_state
    assert app.error
