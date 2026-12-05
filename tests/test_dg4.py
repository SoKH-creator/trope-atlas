from pathlib import Path

from app_actions import load, nav, search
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
    assert recovery.session_state["data_source"] == "소금유리 연대기 시연"


def test_bilingual_detail_and_explicit_scope_transfer():
    app = AppTest.from_file(APP_PATH).run()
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
        button for button in app.button if button.label == "유형 발견으로 범위 보내기"
    ).click().run()
    assert len(app.multiselect(key="dg_transfer_works").value) == 1
    app.button(key="dg_transfer_confirm").click().run()
    assert not app.exception
    assert not app.metric
    assert any("분모 10명" in caption.value for caption in app.caption)
    nav(app, "캐릭터 분포도")
    assert any("GUI 미리보기 — 실제 분석 결과 아님" == item.value for item in app.info)


def test_preview_routes_use_disabled_controls_and_leave_analysis_state_intact():
    app = AppTest.from_file(APP_PATH).run()
    load(app)
    workspace = app.session_state["dg_workspace"]
    before = (dict(workspace.applied), workspace.selected, workspace.transfer)
    for route, charts in (
        ("다항목 유형 후보 탐색", 1),
        ("캐릭터 분포도", 2),
        ("시대별 탐색", 3),
    ):
        nav(app, route)
        assert len(app.get("plotly_chart")) == charts
        assert app.selectbox
        assert all(control.disabled for control in app.selectbox)
        assert any(
            item.value == "GUI 미리보기 — 실제 분석 결과 아님" for item in app.info
        )
        assert (workspace.applied, workspace.selected, workspace.transfer) == before
