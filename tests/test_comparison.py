from pathlib import Path

import pytest
from app_actions import ANALYSIS, apply, load, nav
from streamlit.testing.v1 import AppTest
from synthetic_inputs import register_synthetic

from trope_atlas.analysis.comparison import summarize_scope, work_scope
from trope_atlas.data import load_csvs
from trope_atlas.ui import home


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    header = "feature,char_id,work,char_name\n"
    animated = tmp_path / "char_features_animated.csv"
    live = tmp_path / "char_features_live.csv"
    animated.write_text(
        header + "A,1,W,Ada\nB,1,W,Ada\nB,1,W,Ada\nA,2,W,Ben\nB,2,W,Ben\nC,3,X,Cal\n",
        encoding="utf-8",
    )
    live.write_text(
        header + "A,4,W,Dan\nB,5,Y,Eve\nA,6,Z,Fay\nB,6,Z,Fay\n", encoding="utf-8"
    )
    register_synthetic(monkeypatch, animated)
    register_synthetic(monkeypatch, live)
    return load_csvs([animated, live])


def test_scoped_counts_and_concentration(dataset):
    summary = summarize_scope(dataset, "A", "B", frozenset(dataset.characters))
    assert summary.evidence_by_work == ((("animated", "W"), 2), (("live", "Z"), 1))
    assert summary.top_share == pytest.approx(2 / 3)
    group = work_scope(dataset, [("live", "W"), ("live", "Y")])
    assert group == {"4", "5"}
    r = summarize_scope(dataset, "A", "B", group).association
    assert (r.character_count, r.count_a, r.count_b, r.cooccurrence_count) == (
        2,
        1,
        1,
        0,
    )
    assert (
        r.expected,
        r.support,
        r.lift,
        r.confidence_a_to_b,
        r.confidence_b_to_a,
    ) == (0.5, 0, 0, 0, 0)
    empty = summarize_scope(dataset, "A", "B", work_scope(dataset, []))
    assert empty.top_share is None
    assert (
        empty.association.support
        is empty.association.expected
        is empty.association.lift
        is None
    )
    only_a = summarize_scope(dataset, "A", "B", frozenset({"4"})).association
    assert only_a.expected == only_a.confidence_a_to_b == 0
    assert only_a.lift is only_a.confidence_b_to_a is None


def test_comparison_flow(dataset, monkeypatch):
    monkeypatch.setattr(home, "_load_dataset", lambda source: dataset)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    load(app)
    nav(app, ANALYSIS)
    app.selectbox(key="trope_a").set_value(dataset.stable_trope_id("A"))
    app.selectbox(key="trope_b").set_value(dataset.stable_trope_id("B")).run()
    apply(app)
    app.checkbox(key="comparison_open").check().run()
    app.multiselect(key="작품 집합 1").set_value(
        [dataset.resolve_work("W", medium=medium) for medium in ("animated", "live")]
    ).run()
    app.number_input(key=f"dg_{ANALYSIS}_minimum").set_value(3).run()
    apply(app)
    assert not app.exception
    table = next(df.value for df in app.dataframe if "n(A,B)" in df.value).set_index(
        "범위"
    )
    assert table["N"].tolist() == [3, 3, 3, 0]
    assert table["n(A,B)"].tolist() == [2, 1, 2, 0]
    assert table.loc["작품 집합 1", "n(A)"] == 3
    assert not table["최소 동시 등장 충족"].any()
    assert table.loc["애니메이션", "연관성(lift)"] == pytest.approx(1.5)
