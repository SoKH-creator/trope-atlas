from collections.abc import Callable, Iterable, Mapping
from html import escape
from math import log1p
from typing import Literal

import networkx as nx
import plotly.graph_objects as go

from trope_atlas.analysis.frequent_pairs import FrequentPair, FrequentPairsResult

DEFAULT_RELATION_LIMIT = 20
MAX_RELATION_LIMIT = 50
DEFAULT_LAYOUT_SEED = 7
LAYOUT_ALGORITHM = "networkx.spring_layout"
type EdgeMetric = Literal["Count", "Lift"]

_LIFT_STYLES = {
    -1: ("Lift < 1", "#4477AA", "dash"),
    0: ("Lift = 1", "#B9B9B9", "dot"),
    1: ("Lift > 1", "#CC6677", "solid"),
}


def build_network(
    result: FrequentPairsResult,
    limit: int = DEFAULT_RELATION_LIMIT,
    *,
    key: Callable[[str], str] = str,
) -> tuple[nx.Graph, tuple[FrequentPair, ...]]:
    """Build the graph and return its relationships in their original rank order."""
    graph = nx.Graph()
    shown = []
    for pair in result.pairs[: max(0, min(limit, MAX_RELATION_LIMIT))]:
        a, b = key(pair.trope_a), key(pair.trope_b)
        if a == b or graph.has_edge(a, b):
            continue
        graph.add_node(a, frequency=pair.count_a)
        graph.add_node(b, frequency=pair.count_b)
        graph.add_edge(a, b, pair=pair)
        shown.append(pair)
    return graph, tuple(shown)


def _scale(values: Iterable[float], lower: float, upper: float) -> list[float]:
    """Compress large values and use the midpoint for equal values."""
    transformed = [log1p(value) for value in values]
    if not transformed:
        return []
    low, high = min(transformed), max(transformed)
    if low == high:
        return [(lower + upper) / 2] * len(transformed)
    return [
        lower + (upper - lower) * (value - low) / (high - low) for value in transformed
    ]


def layout_positions(
    graph: nx.Graph, *, seed: int = DEFAULT_LAYOUT_SEED
) -> dict[str, tuple[float, float]]:
    ordered = nx.Graph()
    ordered.add_nodes_from(sorted(graph.nodes))
    ordered.add_edges_from(sorted(tuple(sorted(edge)) for edge in graph.edges))
    positions = nx.spring_layout(ordered, seed=seed, weight=None, iterations=75)
    return {node: (float(x), float(y)) for node, (x, y) in positions.items()}


def network_figure(
    graph: nx.Graph,
    metric: EdgeMetric = "Count",
    *,
    label: Callable[[str], str] = str,
    positions: Mapping[str, tuple[float, float]] | None = None,
    node_color: str = "#009E73",
    highlight: frozenset[str] | None = None,
    highlight_color: str | None = None,
) -> go.Figure:
    if positions is None:
        positions = layout_positions(graph)
    edges = list(graph.edges(data="pair"))
    widths = _scale(
        (
            pair.cooccurrence_count if metric == "Count" else pair.lift
            for _, _, pair in edges
        ),
        1,
        6,
    )
    traces = []
    hover_x, hover_y, hover_text = [], [], []
    for (a, b, pair), width in zip(edges, widths, strict=True):
        category = (pair.lift > 1) - (pair.lift < 1)
        _, color, dash = _LIFT_STYLES[category]
        selected = highlight == frozenset((a, b))
        ax, ay = positions[a]
        bx, by = positions[b]
        if selected and highlight_color:
            traces.append(
                go.Scatter(
                    x=[ax, bx],
                    y=[ay, by],
                    mode="lines",
                    line=dict(color=highlight_color, width=width + 5),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
        traces.append(
            go.Scatter(
                x=[ax, bx],
                y=[ay, by],
                mode="lines",
                line=dict(color=color, width=width, dash=dash),
                opacity=1 if highlight is None or selected else 0.28,
                hoverinfo="skip",
                showlegend=False,
            )
        )
        hover_x.append((ax + bx) / 2)
        hover_y.append((ay + by) / 2)
        hover_text.append(
            f"{escape(label(a))} + {escape(label(b))}<br>"
            f"Count {pair.cooccurrence_count:,}<br>"
            f"Support {pair.support:.2%}<br>Lift {pair.lift:.6g}"
        )
    if edges:
        traces.append(
            go.Scatter(
                x=hover_x,
                y=hover_y,
                mode="markers",
                marker=dict(size=12, color="rgba(0,0,0,0)"),
                text=hover_text,
                hovertemplate="%{text}<extra></extra>",
                showlegend=False,
            )
        )
        for legend_label, color, dash in _LIFT_STYLES.values():
            traces.append(
                go.Scatter(
                    x=[None],
                    y=[None],
                    mode="lines",
                    name=legend_label,
                    line=dict(color=color, width=3, dash=dash),
                    hoverinfo="skip",
                )
            )
        frequencies = [graph.nodes[node]["frequency"] for node in graph]
        traces.append(
            go.Scatter(
                x=[positions[node][0] for node in graph],
                y=[positions[node][1] for node in graph],
                mode="markers",
                name="트로프",
                text=[escape(label(node)) for node in graph],
                customdata=frequencies,
                marker=dict(
                    size=_scale(frequencies, 12, 36),
                    color=node_color,
                    line=dict(
                        color=[
                            highlight_color or node_color
                            if highlight and node in highlight
                            else "white"
                            for node in graph
                        ],
                        width=[
                            3 if highlight and node in highlight else 1
                            for node in graph
                        ],
                    ),
                ),
                hovertemplate="%{text}<br>등장 캐릭터 %{customdata:,}명<extra></extra>",
                showlegend=False,
            )
        )
    figure = go.Figure(traces)
    figure.update_layout(
        height=520,
        dragmode="pan",
        hovermode="closest",
        legend=dict(orientation="h", y=1.05, itemclick=False, itemdoubleclick=False),
        margin=dict(l=12, r=12, t=30, b=12),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False, scaleanchor="x"),
    )
    return figure
