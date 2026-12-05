import json
import runpy
from pathlib import Path

from app_actions import ANALYSIS, apply, load, nav
from streamlit.testing.v1 import AppTest

from trope_atlas.analysis import analyze_association
from trope_atlas.data import SQLiteStore, load_csvs
from trope_atlas.data.demo import DEMO_DIR, DEMO_FILES, DEMO_MEDIA, fictional_metadata

ROOT = Path(__file__).resolve().parents[1]


def test_demo_reproduction_and_patterns(tmp_path):
    generator = runpy.run_path(str(ROOT / "scripts" / "generate_demo.py"))
    generator["generate"](tmp_path)
    for packaged in DEMO_DIR.iterdir():
        assert (tmp_path / packaged.name).read_bytes() == packaged.read_bytes()

    data = load_csvs(DEMO_FILES, media=DEMO_MEDIA)
    manifest = json.loads((DEMO_DIR / "manifest.json").read_bytes())
    assert len(data.characters) == manifest["counts"]["characters"] == 1200
    assert len(data.work_key_to_characters) == 120
    assert len(data.trope_ids) == 100
    assert data.report.mapping_count == 12000
    assert {medium: len(ids) for medium, ids in data.medium_to_characters.items()} == {
        "animated": 600,
        "live": 600,
    }
    control = analyze_association(data, "Silver Wake", "Ochre Flag")
    assert (
        control.count_a,
        control.count_b,
        control.cooccurrence_count,
        control.lift,
    ) == (
        600,
        240,
        120,
        1,
    )
    assert len(data.trope_to_characters["Cinder Key"]) == 1
    assert (
        len(
            {
                data.characters[key].work_key
                for key in data.trope_to_characters["Harbor Pact"]
            }
        )
        == 10
    )
    meta = fictional_metadata()
    years = {
        (work["medium"], work["title_en"]): work["fictional_release_year"]
        for work in meta["works"]
    }
    assert set(years) == {(char.medium, char.work) for char in data.characters.values()}
    unknown = [
        char
        for char in data.characters.values()
        if years[(char.medium, char.work)] is None
    ]
    assert len(unknown) == 100
    for decade in range(1980, 2030, 10):
        scope = frozenset(
            key
            for key, char in data.characters.items()
            if decade <= (years[(char.medium, char.work)] or 0) < decade + 10
        )
        result = analyze_association(
            data, "Justice Compass", "Own Verdict", scope=scope
        )
        assert result.character_count == 220
        assert result.cooccurrence_count == (0 if decade < 2000 else 22)
        late = analyze_association(data, "Own Verdict", "Authority Doubt", scope=scope)
        assert late.cooccurrence_count == (22 if decade == 2020 else 0)
    store = SQLiteStore(tmp_path / "local")
    store.ingest_csvs(DEMO_FILES, media=DEMO_MEDIA)
    assert store.load().report.character_count == 1200


def test_v1_demo_app():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    app.radio(key="dg_source").set_value("소금유리 연대기 시연").run()
    load(app)
    assert {m.value for m in app.metric} == {"1,200", "120", "100", "12,000"}
    nav(app, ANALYSIS)
    assert not app.exception
    dataset = app.session_state["d1_synthetic_dataset"]
    app.selectbox(key="trope_a").set_value(dataset.stable_trope_id("Silver Wake"))
    app.selectbox(key="trope_b").set_value(dataset.stable_trope_id("Ochre Flag")).run()
    apply(app)
    assert not app.exception
    assert any("가상 시연 데이터" in item.value for item in app.caption)
    assert any(
        item.label == "동시 등장 수" and item.value == "120" for item in app.metric
    )
