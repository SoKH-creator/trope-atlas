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


def _bounds(points: Iterable[tuple[float, float]]) -> tuple[float, float, float, float]:
    x, y = zip(*points, strict=True)
    return min(x), max(x), min(y), max(y)


def _compact_components(graph, positions):
    components = sorted(
        (sorted(nodes) for nodes in nx.connected_components(graph)),
        key=lambda nodes: (-len(nodes), nodes),
    )
    if len(components) < 2:
        return positions

    boxes = [_bounds(positions[node] for node in nodes) for nodes in components]
    left, right, bottom, top = _bounds(positions.values())
    main_left, main_right, main_bottom, main_top = boxes[0]
    main_span = max(main_right - main_left, main_top - main_bottom)
    gap = 0.04 * max(right - left, top - bottom, 1e-6)
    max_gap = max(0.5 * main_span, 3 * gap)
    center_x, center_y = (left + right) / 2, (bottom + top) / 2
    for factor in (0.75, 1.0):
        offsets = [
            (
                (factor - 1) * ((a + b) / 2 - center_x),
                (factor - 1) * ((c + d) / 2 - center_y),
            )
            for a, b, c, d in boxes
        ]
        shifted = [
            (a + dx, b + dx, c + dy, d + dy)
            for (a, b, c, d), (dx, dy) in zip(boxes, offsets, strict=True)
        ]
        if all(
            b + gap <= e or f + gap <= a or d + gap <= g or h + gap <= c
            for index, (a, b, c, d) in enumerate(shifted)
            for e, f, g, h in shifted[:index]
        ):
            if all(
                any(
                    max(e - b, a - f, g - d, c - h) <= max_gap
                    for other, (e, f, g, h) in enumerate(shifted)
                    if other != index
                )
                for index, (a, b, c, d) in enumerate(shifted)
            ):
                return _translate_components(components, positions, offsets)
            break

    # Place distant or overlapping boxes alongside the largest component.
    offsets = [(0.0, 0.0)]
    left_edge, right_edge = main_left, main_right
    main_y = (main_bottom + main_top) / 2
    for a, b, c, d in boxes[1:]:
        if right_edge - main_right <= main_left - left_edge:
            dx = right_edge + gap - a
            right_edge = b + dx
        else:
            dx = left_edge - gap - b
            left_edge = a + dx
        offsets.append((dx, main_y - (c + d) / 2))
    return _translate_components(components, positions, offsets)


def _translate_components(components, positions, offsets):

    return {
        node: (positions[node][0] + dx, positions[node][1] + dy)
        for nodes, (dx, dy) in zip(components, offsets, strict=True)
        for node in nodes
    }


def _display_ranges(positions):
    if not positions:
        return (-1, 1), (-1, 1)
    left, right, bottom, top = _bounds(positions.values())
    width, height = right - left, top - bottom
    x_pad = 0.1 * (width or height or 1)
    y_pad = 0.1 * (height or width or 1)
    return (left - x_pad, right + x_pad), (bottom - y_pad, top + y_pad)


def network_figure(
    graph: nx.Graph,
    metric: EdgeMetric = "Count",
    *,
    label: Callable[[str], str] = str,
    positions: Mapping[str, tuple[float, float]] | None = None,
    node_color: str = "#009E73",
    highlight: frozenset[str] | None = None,
    highlight_color: str | None = None,
    selectable_edges: bool = False,
) -> go.Figure:
    if positions is None:
        positions = layout_positions(graph)
    positions = _compact_components(graph, positions)
    x_range, y_range = _display_ranges(positions)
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
    hover_x, hover_y, hover_text, hover_keys = [], [], [], []
    for (a, b, pair), width in zip(edges, widths, strict=True):
        category = (pair.lift > 1) - (pair.lift < 1)
        _, color, dash = _LIFT_STYLES[category]
        selected = highlight is not None and a in highlight and b in highlight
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
        hover_keys.append(tuple(sorted((a, b))))
        hover_x.append((ax + bx) / 2)
        hover_y.append((ay + by) / 2)
        hover_text.append(
            f"{escape(label(a))} + {escape(label(b))}<br>"
            f"Count {pair.cooccurrence_count:,}<br>"
            f"Support {pair.support:.2%}<br>Lift {pair.lift:.6g}"
        )
    if graph:
        traces.append(
            go.Scatter(
                x=hover_x,
                y=hover_y,
                mode="markers",
                marker=dict(
                    size=12,
                    color=node_color if selectable_edges else "rgba(0,0,0,0)",
                    opacity=0.46 if selectable_edges else 1,
                ),
                customdata=hover_keys if selectable_edges else None,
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
        frequencies = [graph.nodes[node].get("frequency", 0) for node in graph]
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
        xaxis=dict(visible=False, range=x_range),
        yaxis=dict(visible=False, range=y_range, scaleanchor="x"),
    )
    return figure
