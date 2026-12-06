import pytest
from synthetic_inputs import load_csv

from trope_atlas.analysis.frequent_pairs import (
    FrequentPair,
    FrequentPairsResult,
    analyze_frequent_pairs,
)
from trope_atlas.visualization.network import build_network, network_figure


def test_graph_reuses_ranked_analysis_metrics(tmp_path):
    path = tmp_path / "characters.csv"
    path.write_text(
        "feature,char_id,work,char_name\n"
        "A,1,W,One\nB,1,W,One\nC,1,W,One\n"
        "A,2,W,Two\nB,2,W,Two\nC,3,W,Three\n",
        encoding="utf-8",
    )
    result = analyze_frequent_pairs(load_csv(path), sort_by="lift")
    graph, shown = build_network(result)

    assert shown == result.pairs
    assert not graph.is_directed()
    assert set(graph) == {"A", "B", "C"}
    assert graph.number_of_edges() == len(shown) == 3
    for pair in shown:
        a, b = pair.trope_a, pair.trope_b
        assert graph.nodes[a]["frequency"] == pair.count_a
        assert graph.nodes[b]["frequency"] == pair.count_b
        assert graph.edges[a, b]["pair"] is pair


def test_limits_and_invalid_edges():
    pairs = tuple(FrequentPair("A", f"B{i}", 1, 1, 1, 1, 1) for i in range(60))
    result = FrequentPairsResult(1, len(pairs), pairs)
    assert build_network(result)[1] == pairs[:20]
    graph, shown = build_network(result, 500)
    assert shown == pairs[:50]
    assert graph.number_of_edges() == 50

    duplicate = FrequentPair("B0", "A", 1, 1, 1, 1, 1)
    loop = FrequentPair("Z", "Z", 1, 1, 1, 1, 1)
    graph, shown = build_network(FrequentPairsResult(1, 3, (pairs[0], duplicate, loop)))
    assert shown == pairs[:1]
    assert set(graph) == {"A", "B0"}
    assert graph.number_of_edges() == 1


@pytest.mark.parametrize("metric", ["Count", "Lift"])
def test_empty_and_equal_sizes(metric):
    empty, _ = build_network(FrequentPairsResult(0, 0, ()))
    assert not network_figure(empty, metric).data

    pair = FrequentPair("A", "B", 1, 1, 1, 1, 1)
    graph, _ = build_network(FrequentPairsResult(1, 1, (pair,)))
    figure = network_figure(graph, metric)
    assert figure.data[0].line.width == 3.5
    assert tuple(figure.data[-1].marker.size) == (24, 24)


def test_layout_colors_and_bounded_scaling():
    pairs = (
        FrequentPair("A", "B", 10**10, 100, 100, 0.4, 0.5),
        FrequentPair("A", "C", 10**10, 200, 200, 0.6, 1),
        FrequentPair("A", "D", 10**10, 1, 1, 0.1, 10**8),
    )
    graph, _ = build_network(FrequentPairsResult(10**10, 3, pairs))
    count = network_figure(graph, "Count")
    lift = network_figure(graph, "Lift")
    assert count.to_json() == network_figure(graph, "Count").to_json()
    assert list(count.data[-1].x) == list(lift.data[-1].x)
    assert list(count.data[-1].y) == list(lift.data[-1].y)
    count_widths = [trace.line.width for trace in count.data[:3]]
    lift_widths = [trace.line.width for trace in lift.data[:3]]
    assert count_widths[2] == lift_widths[0] == 1
    assert count_widths[1] == lift_widths[2] == 6
    assert 1 < count_widths[0] < 6
    assert 1 < lift_widths[1] < 6
    assert len({trace.line.color for trace in count.data[:3]}) == 3
    assert min(count.data[-1].marker.size) == 12
    assert max(count.data[-1].marker.size) == 36
    assert "Count 100<br>Support 40.00%<br>Lift 0.5" in count.data[3].text[0]


@pytest.mark.parametrize("separation", [0.25, 1.9, 3.0])
def test_disconnected_layout_keeps_geometry_and_separates_boxes(separation):
    pairs = (
        FrequentPair("A", "B", 1, 1, 1, 1, 1),
        FrequentPair("C", "D", 1, 1, 1, 1, 1),
    )
    graph, _ = build_network(FrequentPairsResult(1, 2, pairs))
    positions = {
        "A": (0, 0),
        "B": (1, 1),
        "C": (separation, 0),
        "D": (separation + 1, 1),
    }
    figure = network_figure(graph, positions=positions)
    a, b, c, d = figure.data[-1].x
    assert b - a == pytest.approx(1)
    assert d - c == pytest.approx(1)
    assert b < c
    if separation == 1.9:
        assert c - a == pytest.approx(0.75 * separation)
    if separation == 3.0:
        assert c - b < 0.2
    low, high = figure.layout.xaxis.range
    assert low < a < d < high
    assert figure.to_json() == network_figure(graph, positions=positions).to_json()
