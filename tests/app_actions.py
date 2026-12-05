from streamlit.testing.v1 import AppTest

ANALYSIS = "연관성 분석"
DISCOVERY = "캐릭터 유형 발견"


def nav(app: AppTest, page: str) -> None:
    app.button(key=f"dg_nav_{page}").click().run()
    assert not app.exception


def auto_discovery(app: AppTest) -> None:
    nav(app, DISCOVERY)
    app.segmented_control(key="dg_discovery_mode").set_value(
        "자동 유형 후보 탐색"
    ).run()
    assert not app.exception


def apply(app: AppTest, page: str = ANALYSIS) -> None:
    app.button(key=f"dg_{page}_apply").click().run()
    assert not app.exception


def load(app: AppTest) -> None:
    app.button(key="dg_load").click().run()
    assert not app.exception


def reload(app: AppTest) -> None:
    nav(app, "데이터 관리")
    load(app)


def search(app: AppTest, query: str, kind: str | None = None) -> None:
    app.text_input(key="dg_search").set_value(query)
    next(button for button in app.button if button.label == "검색").click().run()
    assert not app.exception
    if kind:
        app.segmented_control(key="dg_kind").set_value(kind).run()
        assert not app.exception


def click_text(app: AppTest, text: str) -> None:
    next(button for button in app.button if button.label == text).click().run()
    assert not app.exception
