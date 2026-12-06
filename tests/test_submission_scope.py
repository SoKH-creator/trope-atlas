from pathlib import Path

from app_actions import ANALYSIS, DISCOVERY, apply, auto_discovery, load, nav, search
from streamlit.testing.v1 import AppTest

from trope_atlas.ui.character_map import DISPLAY, MAP
from trope_atlas.ui.eras import ERAS
from trope_atlas.ui.workspace import Conditions

APP = Path(__file__).resolve().parents[1] / "app.py"


def check_hidden(app):
    assert not any(
        ERAS in button.label
        or "연대기에서 보기" in button.label
        or (button.key or "").startswith("d6_")
        for button in app.button
    )
    assert "캐릭터 특성 비교" not in [tab.label for tab in app.tabs]
    assert not app.exception


def test_submission_paths_and_manual_expansion_transfer(tmp_path, monkeypatch):
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    app = AppTest.from_file(APP, default_timeout=30).run()
    load(app)
    check_hidden(app)
    workspace = app.session_state["dg_workspace"]
    workspace.link_history.append((MAP, ERAS, workspace.discovery_mode))
    workspace.transfer = Conditions()
    workspace.transfer_target = ERAS
    app.session_state["dg_route"] = ERAS
    app.run()
    assert app.session_state["dg_route"] == "홈"
    assert not workspace.link_history
    assert workspace.transfer is None

    search(app, "Dawn Testimony", "작품")
    next(b for b in app.button if (b.key or "").startswith("dg_open_")).click().run()
    assert app.button(key="dg_detail_work_analysis")
    _, detail = workspace.history[-1]
    workspace.history[-1] = (ERAS, detail)
    app.run()
    check_hidden(app)
    app.button(key="dg_detail_back").click().run()
    assert app.session_state["dg_route"] == "홈"

    dataset = app.session_state["d1_synthetic_dataset"]
    a, b = (
        dataset.stable_trope_id(name)
        for name in (
            "Justice Driven",
            "Enjoyment of Combat",
        )
    )
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(a)
    app.selectbox(key="trope_b").set_value(b).run()
    apply(app)
    assert app.button(key=f"dg_association_send_{MAP}")
    check_hidden(app)

    nav(app, DISCOVERY)
    draft = "dg_manual_tropes"
    app.multiselect(key=draft).set_value([a, b]).run()
    apply(app, DISCOVERY)
    candidate = next(
        button.key
        for button in app.button
        if (button.key or "").startswith(f"candidate_{draft}_")
    )
    extra = candidate.removeprefix(f"candidate_{draft}_")
    app.button(key=candidate).click().run()
    assert app.multiselect(key=draft).value == [a, b, extra]
    assert app.button(key=candidate).label.startswith("☑")
    assert app.button(key=f"dg_{DISCOVERY}_discard")
    app.button(key="d5_manual_transfer").click().run()
    assert app.multiselect(key="dg_transfer_tropes").value == [a, b]
    app.button(key="dg_transfer_cancel").click().run()
    app.button(key=candidate).click().run()
    assert app.multiselect(key=draft).value == [a, b]
    assert app.button(key=candidate).label.startswith("☐")
    app.button(key=candidate).click().run()
    apply(app, DISCOVERY)
    app.button(key="d5_manual_transfer").click().run()
    assert app.multiselect(key="dg_transfer_tropes").value == [a, b, extra]
    app.selectbox(key="d5_transfer_mode").set_value(DISPLAY).run()
    app.button(key="dg_transfer_confirm").click().run()
    assert workspace.character_map.conditions.tropes == (a, b, extra)

    app.session_state["d5_tab"] = "캐릭터 특성 비교"
    workspace.character_map.tab = "캐릭터 특성 비교"
    app.run()
    check_hidden(app)
    assert app.button(key="d5_fit_map")
    assert app.button(key="d5_discovery_transfer")
    assert not any(b.key == "d5_example" for b in app.button)
    matching = dataset.matching_characters((a, b, extra))
    character = dataset.characters[min(matching)]
    app.text_input(key="d5_character_query").set_value(character.char_name).run()
    app.button(key=f"d5_search_result_{character.internal_id}").click().run()
    assert any((b.key or "").startswith("dg_row_d5_similarity_") for b in app.button)

    auto_discovery(app)
    app.button(key="discovery_run").click().run()
    next(
        b
        for b in app.button
        if (b.key or "").startswith("dg_row_automatic_relationship_")
    ).click().run()
    assert app.button(key="d5_auto_transfer")
    check_hidden(app)
