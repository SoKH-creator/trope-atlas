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

    with ZipFile(raw / "raw_data.zip", "w") as archive:
        archive.writestr("char_features_animated.csv", header + "A,1,W,N\n")
        archive.writestr("char_features_live.csv", header + "B,2,W,N\n")
    app.button[0].click().run()
    assert not app.exception
    assert app.success[0].value == "캐릭터 2개 · 작품 1개 · 트로프 2개 · 고유 매핑 2개"
