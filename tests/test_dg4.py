from pathlib import Path

import pytest
from app_actions import DISCOVERY, apply, auto_discovery, load, nav, search
from streamlit.testing.v1 import AppTest

from trope_atlas.ui import submission_scope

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
        caption.value == "작품 내 등장 캐릭터 비율 · N=10" for caption in app.caption
    )
    assert [metric.label for metric in app.metric] == [
        "등장 캐릭터",
        "고유 트로프",
        "트로프 기록",
    ]
    assert app.metric[0].value == "10명"
    assert (
        len(
            [
                b
                for b in app.button
                if (b.key or "").startswith("dg_open_work_top_people_")
            ]
        )
        == 4
    )
    assert (
        len(
            [
                b
                for b in app.button
                if (b.key or "").startswith("dg_open_work_top_tropes_")
            ]
        )
        == 5
    )
    assert not any("연관성 분석으로 보내기" == b.label for b in app.button)
    next(b for b in app.button if b.label == "전체 트로프 보기").click().run()
    assert any(h.value.startswith("고유 트로프") for h in app.subheader)
    assert any("전체 트로프 목록" in c.value for c in app.caption)
    work = app.session_state["dg_workspace"].history[-1][1][1]
    app.session_state[f"dg_detail_tabs_work_{work}"] = "조합 탐색"
    app.run()
    assert next(b for b in app.button if b.label == "연관성 분석으로 보내기").disabled
    buttons = [b.key for b in app.button if (b.key or "").startswith("dg_add_combo_")]
    for key in buttons[:2]:
        app.button(key=key).click().run()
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
    assert app.button(key="d5_fit_map")


def test_character_detail_uses_active_tab_and_preserves_selection(monkeypatch):
    from trope_atlas.analysis.character_map import CharacterVectors

    similar = CharacterVectors.similar
    calls = []

    def track(self, key, ids):
        calls.append((key, len(ids)))
        return similar(self, key, ids)

    monkeypatch.setattr(CharacterVectors, "similar", track)
    app = AppTest.from_file(APP_PATH).run()
    load(app)
    search(app, "Gabriel Neumann", "캐릭터")
    next(b for b in app.button if b.label == "가브리엘 노이만").click().run()
    workspace = app.session_state["dg_workspace"]
    key = workspace.history[-1][1][1]
    tab = f"dg_detail_tabs_character_{key}"
    assert not calls
    assert any(h.value == "소속 작품" for h in app.subheader)
    choice = next(b for b in app.button if b.label == "+ 선택")
    choice.click().run()
    selected = workspace.selected
    assert len(selected) == 1
    app.button(key="dg_detail_show_combo").click().run()
    assert any(x.label == "선택한 트로프 1개" for x in app.expander)
    assert not calls
    app.session_state[tab] = "관련 데이터"
    app.run()
    assert calls == [(key, 1200)]
    candidates = [
        b for b in app.button if (b.key or "").startswith("dg_row_detail_similarity_")
    ]
    assert len(candidates) == 10
    assert all(not b.key.endswith(key) for b in candidates)
    candidates[0].click().run()
    assert calls == [(key, 1200)]
    assert any(c.value.startswith("공통 트로프 ") for c in app.caption)
    assert workspace.history[-1][1][1] == key
    app.button(key="dg_detail_map").click().run()
    assert workspace.character_map.selections["character"] == key
    assert workspace.selected == selected
    assert not app.get("plotly_chart")
    assert not app.exception


def test_work_detail_does_not_invent_year_or_keep_revoked_data(tmp_path, monkeypatch):
    monkeypatch.setattr(submission_scope, "SHOW_ERAS", True)
    from trope_atlas.data import SQLiteStore
    from trope_atlas.data.local_confirmation import register_csv, revoke_csv

    path = tmp_path / "fixture.csv"
    path.write_text(
        "feature,char_id,work,char_name\nA,1,Unverified Work,One\n"
        "A,1,Unverified Work,One\nB,1,Unverified Work,One\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    register_csv(path, "user:detail-fixture", confirmed=True)
    SQLiteStore(tmp_path).ingest_csvs([path])
    app = AppTest.from_file(APP_PATH).run()
    app.radio(key="dg_source").set_value("로컬 SQLite").run()
    load(app)
    search(app, "Unverified Work", "작품")
    next(b for b in app.button if b.label.startswith("Unverified Work")).click().run()
    assert [metric.value for metric in app.metric] == ["1명", "2개", "2건"]
    app.button(key="dg_detail_timeline").click().run()
    assert any("작품 시작 연도가 미확인" in message.value for message in app.info)
    assert app.session_state["dg_workspace"].transfer is None
    revoke_csv("user:detail-fixture")
    app.run()
    assert not app.metric
    assert app.error


def test_era_navigation_leaves_other_analysis_state_intact(monkeypatch):
    monkeypatch.setattr(submission_scope, "SHOW_ERAS", True)
    app = AppTest.from_file(APP_PATH).run()
    load(app)
    workspace = app.session_state["dg_workspace"]
    before = (dict(workspace.applied), workspace.selected, workspace.transfer)
    nav(app, "시대별 탐색")
    assert [tab.label for tab in app.tabs] == [
        "연대기",
        "등장 추세",
        "캐릭터 유형 변천",
    ]
    assert len(app.get("plotly_chart")) == 1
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
        f"해당 캐릭터 전체 일치 {candidate.count:,}명" == item.value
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

    nav(app, "통합 검색")
    search(app, "", "유형 후보")
    candidate_search = next(
        button
        for button in app.button
        if (button.key or "").startswith("dg_candidate_search_")
    )
    candidate_search.click().run()
    assert not app.exception
    assert app.session_state["dg_workspace"].discovery_mode == "자동 유형 후보 탐색"
    assert len(calls) == 1
    assert any("선택된 후보 · 전체 AND" == item.value for item in app.subheader)
    app.button(key="dg_link_back").click().run()
    assert app.segmented_control(key="dg_kind").value == "유형 후보"
    assert app.button(key=candidate_search.key)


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
