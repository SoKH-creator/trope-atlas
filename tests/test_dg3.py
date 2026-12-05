from pathlib import Path
import tomllib

import pytest
from synthetic_inputs import register_synthetic

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.data import load_csvs
from trope_atlas.data.demo import DEMO_FILES, DEMO_MEDIA, DEMO_SOURCE
from trope_atlas.ui.catalog import build_catalog, search_catalog
from trope_atlas.ui.start_settings import load_start_choice, save_start_choice
from trope_atlas.ui.theme import ON_PRIMARY
from trope_atlas.ui.workspace import Conditions


def test_catalog_bilingual_source_isolation_and_literal_rank(tmp_path, monkeypatch):
    other = tmp_path / "other.csv"
    other.write_text(
        "feature,char_id,work,char_name\n"
        "Justice Compass,animated-0-00-00,Tidal Saltglass Chronicle,Irulen\n"
        "Justice Compass Rose,other,Other,Another\n"
        "Broken Justice Compass,extra,Other,Beta\n",
        encoding="utf-8",
    )
    register_synthetic(monkeypatch, other, source_id="synthetic:other")
    dataset = load_csvs((*DEMO_FILES, other), media=(*DEMO_MEDIA, "animated"))
    catalog = build_catalog(dataset)
    tropes = catalog["trope"]
    exact = search_catalog(tropes.values(), "정의의 나침반")
    assert len(exact) == 1
    assert exact[0].source == DEMO_SOURCE
    assert exact[0].key == dataset.trope_ids[DEMO_SOURCE, "Justice Compass"]
    assert search_catalog(tropes.values(), "Justice Compass")[-2:] == [
        tropes[dataset.trope_ids["synthetic:other", name]]
        for name in ("Justice Compass Rose", "Broken Justice Compass")
    ]
    for kind in ("character", "work", "trope"):
        external = [
            entry
            for entry in catalog[kind].values()
            if entry.source == "synthetic:other"
        ]
        assert external and all(entry.label == entry.original for entry in external)
    characters = catalog["character"]
    aliased = next(
        entry for entry in characters.values() if entry.korean and entry.aliases
    )
    assert aliased in search_catalog(characters.values(), aliased.aliases[0])


def test_saved_choice_revalidates_location_and_format(tmp_path, monkeypatch):
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path))
    assert load_start_choice(("demo",)) is None
    save_start_choice("demo")
    assert load_start_choice(("demo",)) == "demo"
    with pytest.raises(ValueError):
        load_start_choice(("another",))
    path = tmp_path / ".trope-atlas-start.json"
    path.write_bytes(b"{broken")
    with pytest.raises(ValueError):
        load_start_choice(("demo",))


def test_transfer_excludes_scope_without_empty_population():
    original = Conditions(AnalysisFilters(medium="live", works=("W",)), ("A", "B"))
    assert original.transfer(medium=False, works=False, tropes=False) == Conditions()
    assert original.transfer(medium=True, works=True, tropes=True) == original


def _contrast(first: str, second: str) -> float:
    def luminance(hex_color: str) -> float:
        rgb = [int(hex_color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
        linear = [
            (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in rgb
        ]
        return sum(
            value * weight
            for value, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True)
        )

    dark, light = sorted(map(luminance, (first, second)))
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_olive_cream_text_contrast(mode):
    path = Path(__file__).resolve().parents[1] / ".streamlit" / "config.toml"
    roles = tomllib.loads(path.read_text(encoding="utf-8"))["theme"][mode]
    for foreground in ("textColor", "grayColor"):
        for background in ("backgroundColor", "secondaryBackgroundColor"):
            assert _contrast(roles[foreground], roles[background]) >= 4.5
    assert _contrast(roles["primaryColor"], ON_PRIMARY[mode]) >= 4.5
