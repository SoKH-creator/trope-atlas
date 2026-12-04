import streamlit as st

from trope_atlas.analysis import AnalysisFilters, FrequentPair, FrequentPairSort
from trope_atlas.analysis.frequent_pairs import analyze_frequent_pairs
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Dataset
from trope_atlas.ui.explorer import reset_evidence
from trope_atlas.visualization.network import (
    DEFAULT_RELATION_LIMIT,
    MAX_RELATION_LIMIT,
    build_network,
    network_figure,
)

_RESULT = "discovery_result"
_PAIR = "discovery_pair"
_SUPPORT = "discovery_support"
_SORT = "discovery_sort"
_LIMIT = "discovery_limit"
_GRAPH_LIMIT = "discovery_graph_limit"
_GRAPH_METRIC = "discovery_graph_metric"
_GRAPH_PAIR = "discovery_graph_pair"
_SORT_LABELS: dict[FrequentPairSort, str] = {
    "count": "Count",
    "support": "Support",
    "lift": "Lift",
}


def reset_discovery() -> None:
    _clear_result()
    for key in (_SUPPORT, _SORT, _LIMIT, _GRAPH_METRIC):
        st.session_state.pop(key, None)


def _clear_result() -> None:
    for key in (_RESULT, _PAIR, _GRAPH_PAIR, _GRAPH_LIMIT):
        st.session_state.pop(key, None)


def _apply_pair(dataset: Dataset, pairs: tuple[FrequentPair, ...], key: str) -> None:
    index = st.session_state.get(key)
    if index is not None:
        pair = pairs[index]
        st.session_state["trope_a"] = dataset.stable_trope_id(pair.trope_a)
        st.session_state["trope_b"] = dataset.stable_trope_id(pair.trope_b)
        reset_evidence()


def render_discovery(
    dataset: Dataset,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    analysis: StoreAnalysis | None = None,
) -> None:
    st.header("빈발 트로프 조합 탐색")
    count = len(dataset.characters) if scope is None else len(scope)
    st.caption(f"현재 분석 범위 캐릭터 수 {count:,}명")
    st.caption(
        "Lift는 독립 가정 대비 동시 등장 강도입니다. "
        "Lift만으로 인과관계나 통계적 유의성을 판단할 수 없습니다."
    )
    if not count:
        _clear_result()
        st.info("빈 범위에서는 조합을 탐색할 수 없습니다.")
        return

    columns = st.columns(3)
    support_percent = columns[0].number_input(
        "최소 Support (%)", 0.0, 100.0, step=0.1, key=_SUPPORT
    )
    sort_by = columns[1].radio(
        "조합 정렬", list(_SORT_LABELS), format_func=_SORT_LABELS.__getitem__, key=_SORT
    )
    limit = columns[2].number_input("최대 결과 개수", 1, 500, 100, step=1, key=_LIMIT)
    context = (
        analysis.fingerprint if analysis else None,
        filters.medium,
        frozenset(filters.works),
        frozenset(filters.work_keys or ()),
        filters.min_cooccurrence,
        support_percent,
        sort_by,
        limit,
    )
    cached = st.session_state.get(_RESULT)
    if cached is not None and cached[0] != context:
        _clear_result()
        cached = None

    requested = st.button("빈발 조합 탐색", key="discovery_run")
    if requested:
        _clear_result()
    if not requested and cached is None:
        st.caption("빈발 조합 탐색 버튼을 눌러 계산하세요.")
        return
    if requested or analysis:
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
        st.session_state[_RESULT] = (context, None if analysis else result)
    else:
        result = cached[1]
    if not result.pairs:
        st.info("현재 범위와 조건에 해당하는 트로프 조합이 없습니다.")
        return
    st.dataframe(
        [
            {
                "트로프 A": dataset.trope_display_label(pair.trope_a),
                "트로프 B": dataset.trope_display_label(pair.trope_b),
                "Count": pair.cooccurrence_count,
                "Support": pair.support,
                "Lift": pair.lift,
            }
            for pair in result.pairs
        ],
        hide_index=True,
        column_config={
            "Support": st.column_config.NumberColumn(format="percent"),
            "Lift": st.column_config.NumberColumn(format="%.3f"),
        },
    )
    _render_pair_picker(dataset, result.pairs, "연관성을 분석할 조합", _PAIR)

    st.subheader("트로프 관계 그래프")
    maximum = min(MAX_RELATION_LIMIT, len(result.pairs))
    columns = st.columns(2)
    graph_limit = columns[0].number_input(
        "표시할 관계 수",
        1,
        maximum,
        min(DEFAULT_RELATION_LIMIT, maximum),
        step=1,
        key=_GRAPH_LIMIT,
        disabled=maximum == 1,
        on_change=st.session_state.pop,
        args=(_GRAPH_PAIR, None),
    )
    metric = columns[1].radio("연결선 굵기", ("Count", "Lift"), key=_GRAPH_METRIC)
    st.caption(
        "노드 크기는 트로프가 등장한 캐릭터 수를 나타냅니다. "
        "Count는 두 트로프가 함께 등장한 캐릭터 수, Lift는 독립 가정 대비 동시 등장 비율입니다. "
        "선 중앙에서 Count, Support, Lift를 확인할 수 있습니다. "
        "Support는 분석 범위에서 두 트로프가 함께 등장한 캐릭터의 비율입니다."
    )
    graph, shown = build_network(result, graph_limit, key=dataset.stable_trope_id)
    st.plotly_chart(
        network_figure(
            graph,
            metric,
            label=dataset.trope_display_label,
            positions=analysis.positions(graph, filters=filters, limit=graph_limit)
            if analysis
            else None,
        ),
        key="discovery_graph",
        config={"scrollZoom": True, "displaylogo": False},
    )
    _render_pair_picker(dataset, shown, "그래프에서 분석할 관계", _GRAPH_PAIR)


def _render_pair_picker(
    dataset: Dataset, pairs: tuple[FrequentPair, ...], label: str, key: str
) -> None:
    selection = st.selectbox(
        label,
        range(len(pairs)),
        index=None,
        format_func=lambda index: (
            f"{index + 1}. {dataset.trope_display_label(pairs[index].trope_a)} + {dataset.trope_display_label(pairs[index].trope_b)}"
        ),
        key=key,
    )
    st.button(
        "연관성 분석에 적용",
        key=f"{key}_apply",
        disabled=selection is None,
        on_click=_apply_pair,
        args=(dataset, pairs, key),
    )
