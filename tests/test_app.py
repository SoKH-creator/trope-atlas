from pathlib import Path
from zipfile import ZipFile

from streamlit.testing.v1 import AppTest

from trope_atlas.ui import home

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
DASHBOARD_LABELS = {"전체 캐릭터 ID", "고유 작품", "고유 트로프", "고유 매핑"}


def dashboard_metrics(app: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in app.metric if m.label in DASHBOARD_LABELS}


def association_metrics(app: AppTest) -> dict[str, str]:
    return {m.label: m.value for m in app.metric if m.label not in DASHBOARD_LABELS}


def test_home_renders() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert app.title[0].value == "Trope Atlas"
    assert not app.metric
    assert "데이터 확인" in app.info[0].value


def test_home_loads_example() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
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


def test_home_analyzes_pair_across_reruns(monkeypatch) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.button[0].click().run()

    def unexpected_reload(source):
        raise AssertionError(f"Unexpected reload of {source}")

    monkeypatch.setattr(home, "_load_dataset", unexpected_reload)
    monkeypatch.setattr(home, "summarize_dataset", unexpected_reload)
    app.selectbox(key="trope_a").set_value("Secret Identity").run()
    app.selectbox(key="trope_b").set_value("Secret Identity").run()
    assert not association_metrics(app)
    assert "서로 다른" in app.info[0].value
    app.selectbox(key="trope_b").set_value("Reluctant Hero").run()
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


def test_home_clears_pair_when_reloading_or_switching_sources(monkeypatch) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.button[0].click().run()
    app.selectbox(key="trope_a").set_value("Secret Identity")
    app.selectbox(key="trope_b").set_value("Reluctant Hero")
    app.run()
    assert association_metrics(app)

    app.button[0].click().run()
    assert all(select.value is None for select in app.selectbox)
    assert not association_metrics(app)
    assert dashboard_metrics(app)
    app.selectbox(key="trope_a").set_value("Secret Identity").run()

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
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.button[0].click().run()
    assert not app.exception
    assert not app.selectbox
    assert dashboard_metrics(app) == dict.fromkeys(DASHBOARD_LABELS, "0")
    assert not app.get("vega_lite_chart")
    assert "분석할 캐릭터가 없습니다" in app.info[0].value


def test_home_checks_local_data(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.radio[0].set_value("로컬 ALOHA").run()
    app.button[0].click().run()
    assert not app.exception
    assert "찾을 수 없습니다" in app.error[0].value

    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    header = "feature,char_id,work,char_name\n"
    (raw / "char_features_animated.csv").write_text(
        header + "A,1,W,N\n", encoding="utf-8"
    )
    app.button[0].click().run()
    assert not app.exception
    assert dashboard_metrics(app)["전체 캐릭터 ID"] == "1"
    assert not app.selectbox
    assert "두 개 이상" in app.info[0].value

    with ZipFile(raw / "raw_data.zip", "w") as archive:
        archive.writestr("char_features_animated.csv", header + "A,1,W,N\n")
        archive.writestr("char_features_live.csv", header + "B,2,W,N\n")
    app.button[0].click().run()
    assert not app.exception
    assert dashboard_metrics(app) == {
        "전체 캐릭터 ID": "2",
        "고유 작품": "1",
        "고유 트로프": "2",
        "고유 매핑": "2",
    }
    assert app.dataframe[0].value["매체"].tolist() == ["animated", "live"]
