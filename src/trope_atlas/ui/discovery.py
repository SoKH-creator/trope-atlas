from dataclasses import replace
from functools import partial
from itertools import combinations

import networkx as nx
import streamlit as st

from trope_atlas.analysis import (
    AnalysisFilters,
    FrequentPair,
    FrequentPairSort,
    analyze_association,
)
from trope_atlas.analysis.frequent_pairs import analyze_frequent_pairs
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Dataset
from trope_atlas.ui.explorer import render_evidence, render_expansion, validate_panel
from trope_atlas.ui.labels import trope_label
from trope_atlas.ui.resources import LIFT, MEDIA, SUPPORT
from trope_atlas.ui.result_table import render_selectable_results, retain_selection
from trope_atlas.ui.theme import GRAPH_SECONDARY, PRIMARY
from trope_atlas.ui.workspace import Conditions, Workspace
from trope_atlas.visualization.network import (
    DEFAULT_RELATION_LIMIT,
    MAX_RELATION_LIMIT,
    build_network,
    layout_positions,
    network_figure,
)

_RESULT = "discovery_result"
_RELATIONS = "dg_active_relationships"
_GRAPH_LAYOUTS = "dg_network_layouts"
_SUPPORT = "discovery_support"
_SORT = "discovery_sort"
_LIMIT = "discovery_limit"
_GRAPH_LIMIT = "discovery_graph_limit"
_GRAPH_METRIC = "discovery_graph_metric"
_SORT_LABELS: dict[FrequentPairSort, str] = {
    "count": "동시 등장 수",
    "support": SUPPORT,
    "lift": LIFT,
}


def reset_discovery() -> None:
    _clear_result()
    for key in (_SUPPORT, _SORT, _LIMIT, _GRAPH_METRIC):
        st.session_state.pop(key, None)


def _clear_result() -> None:
    for key in (_RESULT, _GRAPH_LIMIT):
        st.session_state.pop(key, None)


def _pair_id(dataset, pair) -> tuple[str, str]:
    a, b = sorted(
        (dataset.stable_trope_id(pair.trope_a), dataset.stable_trope_id(pair.trope_b))
    )
    return a, b


def _relationship_state(name, context):
    states = st.session_state.setdefault(_RELATIONS, {})
    cached = states.get(name)
    if cached is None or cached[0] != context:
        cached = states[name] = (context, {})
    return cached[1]


def render_automatic_controls() -> tuple[float, FrequentPairSort, int, float, bool]:
    minimum_lift = st.number_input(
        "최소 연관성(lift)", min_value=0.0, step=0.1, key="dg_minimum_lift"
    )
    with st.expander("자동 탐색 세부 설정"):
        columns = st.columns(3)
        support_percent = columns[0].number_input(
            f"최소 {SUPPORT} (%)", 0.0, 100.0, step=0.1, key=_SUPPORT
        )
        sort_by = columns[1].selectbox(
            "실행 상한의 후보 선정 기준",
            list(_SORT_LABELS),
            format_func=_SORT_LABELS.__getitem__,
            key=_SORT,
        )
        limit = columns[2].number_input(
            "최대 결과 개수", 1, 500, 100, step=1, key=_LIMIT
        )
    requested = st.button("빈발 조합 탐색", key="discovery_run", type="primary")
    return support_percent, sort_by, limit, minimum_lift, requested


def render_discovery(
    dataset: Dataset,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    analysis: StoreAnalysis | None = None,
    workspace: Workspace,
    mode: str,
    selected: tuple[str, ...],
    automatic: tuple[float, FrequentPairSort, int, float, bool] | None = None,
    open_character=None,
) -> None:
    if mode == "수동 조합 탐색":
        _render_manual(
            dataset, filters, scope, selected, analysis, workspace, open_character
        )
        return
    assert automatic is not None
    support_percent, sort_by, limit, minimum_lift, requested = automatic
    st.subheader("빈발 트로프 조합 결과")
    count = len(dataset.characters) if scope is None else len(scope)
    st.caption(f"현재 분석 범위 캐릭터 수 {count:,}명")
    if not count:
        _clear_result()
        st.info("빈 범위에서는 조합을 탐색할 수 없습니다.")
        return

    context = (
        analysis.fingerprint if analysis else None,
        filters.medium,
        frozenset(filters.works),
        filters.work_keys,
        filters.min_cooccurrence,
        support_percent,
        sort_by,
        limit,
        minimum_lift,
    )
    cached = st.session_state.get(_RESULT)
    if cached is not None and cached[0][:5] != context[:5]:
        _clear_result()
        cached = None
    if cached is not None and cached[0][5:] != context[5:]:
        st.info(
            "세부 설정에 미적용 변경이 있습니다. 아래에는 이전 실행 결과가 표시됩니다."
        )

    if requested:
        _clear_result()
    if not requested and cached is None:
        st.caption("빈발 조합 탐색 버튼을 눌러 계산하세요.")
        return
    if not requested:
        context = cached[0]
    st.caption(
        f"실행 조건 · 최소 등장 비율 {context[5]:g}% · {_SORT_LABELS[context[6]]} 정렬 · 최대 {context[7]:,}개"
    )
    if requested:
        _, _, _, _, _, support_percent, sort_by, limit, _ = context
        with st.spinner("빈발 트로프 조합을 계산하는 중…"):
            if analysis:
                result = analysis.frequent_pairs(
                    filters=filters,
                    min_support=support_percent / 100,
                    sort_by=sort_by,
                    limit=limit,
                )
            else:
                result = analyze_frequent_pairs(
                    dataset,
                    scope=scope,
                    min_cooccurrence=filters.min_cooccurrence,
                    min_support=support_percent / 100,
                    sort_by=sort_by,
                    limit=limit,
                )
        st.session_state[_RESULT] = (context, result)
    else:
        result = cached[1]
    pairs = tuple(pair for pair in result.pairs if pair.lift >= context[8])
    if not pairs:
        st.info("현재 범위와 조건에 해당하는 트로프 조합이 없습니다.")
        return
    _render_automatic_results(
        dataset, pairs, scope, workspace, context, result, filters, analysis
    )


@st.fragment
def _render_automatic_results(
    dataset, pairs, scope, workspace, context, result, filters, analysis
):
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    name = "automatic_relationship"
    relationship = _relationship_state(name, (workspace.fingerprint, context))
    st.caption(f"검색 엔진이 보유한 후보 {len(pairs):,}개 · 실행 상한 {context[7]:,}개")
    active = _render_relationship_rows(
        dataset, pairs, scope, workspace, name, relationship
    )
    st.subheader("트로프 관계망")
    maximum = min(MAX_RELATION_LIMIT, len(pairs))
    columns = st.columns(2)
    graph_limit = columns[0].number_input(
        "표시할 관계 수",
        1,
        maximum,
        min(DEFAULT_RELATION_LIMIT, maximum),
        step=1,
        key=_GRAPH_LIMIT,
        disabled=maximum == 1,
    )
    metric = columns[1].radio(
        "연결선 굵기",
        ("Count", "Lift"),
        format_func={"Count": "동시 등장 수", "Lift": LIFT}.__getitem__,
        key=_GRAPH_METRIC,
    )
    graph, shown = build_network(
        replace(result, pairs=pairs), graph_limit, key=dataset.stable_trope_id
    )
    _render_network(
        dataset,
        graph,
        pairs,
        shown,
        active,
        filters,
        scope,
        workspace,
        name=name,
        metric=metric,
        analysis=analysis,
        limit=graph_limit,
    )
    validate_panel(validate)


def _render_relationship_rows(dataset, pairs, scope, workspace, name, selection):
    def identity(pair):
        return _pair_id(dataset, pair)

    counts = {identity(pair): _pair_work_count(dataset, pair, scope) for pair in pairs}

    def label(pair):
        return " + ".join(trope_label(dataset, key) for key in identity(pair))

    columns = (
        ("조합", lambda pair: label(pair).casefold(), False),
        ("캐릭터 수", lambda pair: pair.cooccurrence_count, True),
        ("작품 수", lambda pair: counts[identity(pair)], True),
        (SUPPORT, lambda pair: pair.support, True),
        (LIFT, lambda pair: pair.lift, True),
    )
    return render_selectable_results(
        pairs,
        columns,
        identity,
        lambda pair: (
            label(pair),
            pair.cooccurrence_count,
            counts[identity(pair)],
            f"{pair.support:.2%}",
            f"{pair.lift:.3f}",
        ),
        name=name,
        size=15,
        sorts=workspace.sorts,
        pages=workspace.tabs,
        selections=selection,
        widths=(44, 14, 12, 14, 16),
    )


def _render_network(
    dataset,
    graph,
    pairs,
    shown,
    active,
    filters,
    scope,
    workspace,
    *,
    name,
    metric="Count",
    analysis=None,
    limit=None,
):
    selected = next((pair for pair in pairs if _pair_id(dataset, pair) == active), None)
    visible = active is not None and any(
        _pair_id(dataset, pair) == active for pair in shown
    )
    legend = "동시 등장 수" if metric == "Count" else LIFT
    st.caption(
        f"연결선 굵기 · {legend} / 노드 크기 · 등장 캐릭터 수 / 선택 관계 · 선과 양 끝 노드 강조"
    )
    with st.container(key=f"ta_chart_panel_{name}"):
        chart, inspector = st.columns((3, 1))
        with chart:
            layouts = st.session_state.setdefault(_GRAPH_LAYOUTS, {})
            shape = (
                workspace.fingerprint,
                filters,
                tuple(graph.nodes),
                tuple(graph.edges),
            )
            saved = layouts.get(name)
            if saved is None or saved[0] != shape:
                positions = (
                    analysis.positions(graph, filters=filters, limit=limit)
                    if analysis is not None and limit is not None
                    else layout_positions(graph)
                )
                layouts[name] = (shape, positions)
            figure = network_figure(
                graph,
                metric,
                label=partial(trope_label, dataset),
                node_color=GRAPH_SECONDARY[st.context.theme.type or "light"],
                highlight=frozenset(active) if visible else None,
                highlight_color=PRIMARY[st.context.theme.type or "light"],
                positions=layouts[name][1],
            )
            figure.update_layout(height=480, uirevision=str(shape))
            st.plotly_chart(
                figure,
                key=f"dg_graph_{name}",
                config={"scrollZoom": True, "displaylogo": False},
            )
            if st.button("차트 확대", key=f"dg_enlarge_{name}"):
                _enlarge_network(
                    figure,
                    name,
                    analysis.validate
                    if analysis
                    else dataset.require_current_permission,
                )
        with inspector, st.container(border=True, key=f"ta_inspector_{name}"):
            st.subheader("선택된 관계")
            if selected is None:
                st.caption("결과 목록에서 관계를 선택하세요.")
            else:
                for key in active:
                    st.write(trope_label(dataset, key))
                st.caption(f"{LIFT} {selected.lift:.3f}")
                st.caption(f"동시 등장 {selected.cooccurrence_count:,}명")
                st.caption(f"작품 수 {_pair_work_count(dataset, selected, scope):,}개")
                st.caption(f"{SUPPORT} {selected.support:.2%}")
                if not visible:
                    st.caption("현재 관계망 표시 범위에 포함되지 않은 관계입니다.")
            population = len(dataset.characters) if scope is None else len(scope)
            works = filters.work_keys
            work_scope = "전체" if works is None else f"{len(works):,}개"
            st.caption(
                f"적용 범위 · {MEDIA[filters.medium]} · 작품 {work_scope} · N={population:,}"
            )
            if st.button(
                "연관성 분석에 적용",
                key=f"dg_apply_{name}",
                disabled=selected is None,
            ):
                workspace.transfer = Conditions(filters, active)
                st.rerun()


def _pair_work_count(dataset: Dataset, pair: FrequentPair, scope) -> int:
    members = dataset.trope_postings(pair.trope_a) & dataset.trope_postings(
        pair.trope_b
    )
    if scope is not None:
        members &= scope
    return len({dataset.characters[member].work_key for member in members})


@st.fragment
def _render_manual(
    dataset, filters, scope, selected, analysis, workspace, open_character
) -> None:
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    st.subheader("트로프 관계망")
    if not selected:
        st.info("트로프를 선택하고 분석 실행을 누르세요.")
        return
    name = "manual_relationship"
    context = (workspace.fingerprint, filters, selected)
    cache = st.session_state.get("dg_manual_network")
    if cache is None or cache[0] != context:
        graph = nx.Graph()
        pairs = []
        for a, b in combinations(selected, 2):
            result = (
                analysis.association(a, b, filters=filters)
                if analysis
                else analyze_association(dataset, a, b, scope=scope)
            )
            if result.lift is not None:
                pair = FrequentPair(
                    a,
                    b,
                    result.count_a,
                    result.count_b,
                    result.cooccurrence_count,
                    result.support,
                    result.lift,
                )
                pairs.append(pair)
                graph.add_node(a, frequency=result.count_a)
                graph.add_node(b, frequency=result.count_b)
                graph.add_edge(a, b, pair=pair)
        cache = st.session_state["dg_manual_network"] = (context, graph, tuple(pairs))
    _, graph, pairs = cache
    selection = _relationship_state(name, context)
    if pairs:
        st.caption(
            "각 관계의 지표는 두 트로프의 통계입니다. 전체 수동 조합의 AND 근거는 아래에 표시됩니다."
        )
        active = _render_relationship_rows(
            dataset, pairs, scope, workspace, name, selection
        )
        _render_network(
            dataset, graph, pairs, pairs, active, filters, scope, workspace, name=name
        )
    else:
        retain_selection(selection, name, ())
        st.caption("연관성을 표시할 수 있는 트로프 쌍을 선택하세요.")
    render_expansion(
        dataset,
        selected,
        list(dataset.trope_id_to_characters),
        filters,
        scope,
        analysis=analysis,
        allow_add=False,
        candidate_limit=15,
        draft_widget="dg_manual_tropes",
        draft_limit=10,
    )
    render_evidence(
        dataset,
        selected,
        filters,
        scope,
        name="manual_evidence",
        open_character=open_character,
    )
    validate_panel(validate)


@st.dialog("차트 확대", width="large")
def _enlarge_network(figure, name, validate) -> None:
    validate_panel(validate)
    with st.container(key="ta_enlarged_network"):
        figure = figure.update_layout(
            height=None, autosize=True, margin=dict(l=20, r=20, t=40, b=20)
        )
        st.plotly_chart(
            figure,
            height="stretch",
            key=f"dg_large_network_{name}",
            config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True},
        )
