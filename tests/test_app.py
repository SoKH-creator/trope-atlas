from pathlib import Path
from zipfile import ZipFile

from streamlit.testing.v1 import AppTest

from trope_atlas.ui import home

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_home_renders() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert app.title[0].value == "Trope Atlas"


def test_home_loads_example() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.button[0].click().run()

    assert not app.exception
    assert app.success[0].value == "캐릭터 2개 · 작품 2개 · 트로프 2개 · 고유 매핑 3개"


def test_home_analyzes_pair_across_reruns(monkeypatch) -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.button[0].click().run()

    def unexpected_reload(source):
        raise AssertionError(f"Unexpected reload of {source}")

    monkeypatch.setattr(home, "_load_dataset", unexpected_reload)
    app.selectbox(key="trope_a").set_value("Secret Identity").run()
    app.selectbox(key="trope_b").set_value("Secret Identity").run()
    assert not app.metric
    assert "서로 다른" in app.info[0].value
    app.selectbox(key="trope_b").set_value("Reluctant Hero").run()
    app.run()

    assert not app.exception
    assert {metric.label: metric.value for metric in app.metric} == {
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
    assert app.metric

    app.button[0].click().run()
    assert all(select.value is None for select in app.selectbox)
    assert not app.metric
    app.selectbox(key="trope_a").set_value("Secret Identity").run()

    app.radio[0].set_value("로컬 ALOHA").run()
    assert not app.selectbox
    app.radio[0].set_value("합성 예제").run()
    assert not app.success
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
    assert not app.success


def test_home_handles_empty_dataset(tmp_path, monkeypatch) -> None:
    example = tmp_path / "examples" / "characters.csv"
    example.parent.mkdir()
    example.write_text("feature,char_id,work,char_name\n", encoding="utf-8")
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    app = AppTest.from_file(str(APP_PATH)).run()
    app.button[0].click().run()
    assert not app.exception
    assert not app.selectbox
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
    assert "캐릭터 1개" in app.success[0].value
    assert not app.selectbox
    assert "두 개 이상" in app.info[0].value

    with ZipFile(raw / "raw_data.zip", "w") as archive:
        archive.writestr("char_features_animated.csv", header + "A,1,W,N\n")
        archive.writestr("char_features_live.csv", header + "B,2,W,N\n")
    app.button[0].click().run()
    assert not app.exception
    assert app.success[0].value == "캐릭터 2개 · 작품 1개 · 트로프 2개 · 고유 매핑 2개"
