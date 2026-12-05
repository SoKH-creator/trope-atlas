from functools import partial

import streamlit as st

from trope_atlas.analysis import AnalysisFilters, FrequentPair, FrequentPairSort
from trope_atlas.analysis.frequent_pairs import analyze_frequent_pairs
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Dataset
from trope_atlas.ui.labels import trope_label
from trope_atlas.ui.resources import LIFT, SUPPORT
from trope_atlas.ui.theme import GRAPH_SECONDARY
from trope_atlas.ui.workspace import Conditions, Workspace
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
    "count": "동시 등장 수",
    "support": SUPPORT,
    "lift": LIFT,
}


def reset_discovery() -> None:
    _clear_result()
    for key in (_SUPPORT, _SORT, _LIMIT, _GRAPH_METRIC):
        st.session_state.pop(key, None)


def _clear_result() -> None:
    for key in (_RESULT, _PAIR, _GRAPH_PAIR, _GRAPH_LIMIT):
        st.session_state.pop(key, None)


def _apply_pair(dataset, pairs, key, filters, workspace) -> None:
    index = st.session_state.get(key)
    if index is not None:
        pair = pairs[index]
        workspace.transfer = Conditions(
            filters,
            (
                dataset.stable_trope_id(pair.trope_a),
                dataset.stable_trope_id(pair.trope_b),
            ),
        )


def render_discovery(
    dataset: Dataset,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    analysis: StoreAnalysis | None = None,
    workspace: Workspace,
    inspector=None,
) -> None:
    st.subheader("빈발 트로프 조합 탐색")
    count = len(dataset.characters) if scope is None else len(scope)
    st.caption(f"현재 분석 범위 캐릭터 수 {count:,}명")
    if not count:
        _clear_result()
        st.info("빈 범위에서는 조합을 탐색할 수 없습니다.")
        return

    columns = st.columns(3)
    support_percent = columns[0].number_input(
        f"최소 {SUPPORT} (%)", 0.0, 100.0, step=0.1, key=_SUPPORT
    )
    sort_by = columns[1].selectbox(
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
    if cached is not None and cached[0][:5] != context[:5]:
        _clear_result()
        cached = None
    if cached is not None and cached[0][5:] != context[5:]:
        st.info(
            "세부 설정에 미적용 변경이 있습니다. 아래에는 이전 실행 결과가 표시됩니다."
        )

    requested = st.button("빈발 조합 탐색", key="discovery_run")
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
    if requested or analysis:
        _, _, _, _, _, support_percent, sort_by, limit = context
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
    st.subheader("트로프 관계망")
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
    metric = columns[1].radio(
        "연결선 굵기",
        ("Count", "Lift"),
        format_func={"Count": "동시 등장 수", "Lift": LIFT}.__getitem__,
        key=_GRAPH_METRIC,
    )
    st.caption(
        "노드 크기는 트로프가 등장한 캐릭터 수를 나타냅니다. "
        "선 중앙에 동시 등장 수와 등장 비율, 연관성(lift)이 표시됩니다. "
        "관계를 선택하면 선이 강조됩니다. 표시 개수와 강조를 바꿔도 분석 분모는 유지됩니다."
    )
    graph, shown = build_network(result, graph_limit, key=dataset.stable_trope_id)
    picked = st.session_state.get(_GRAPH_PAIR)
    selected_pair = (
        shown[picked] if picked is not None and picked < len(shown) else None
    )
    if inspector is not None:
        with inspector:
            if selected_pair:
                st.write(trope_label(dataset, selected_pair.trope_a))
                st.write(trope_label(dataset, selected_pair.trope_b))
                st.caption(f"동시 등장 {selected_pair.cooccurrence_count:,}명")
                st.caption(f"{SUPPORT} {selected_pair.support:.1%}")
                st.caption(f"{LIFT} {selected_pair.lift:.2f}")
            else:
                st.caption("관계망에서 분석할 조합을 선택하세요.")
    highlight = (
        frozenset(
            map(dataset.stable_trope_id, (selected_pair.trope_a, selected_pair.trope_b))
        )
        if selected_pair
        else None
    )
    st.plotly_chart(
        network_figure(
            graph,
            metric,
            label=partial(trope_label, dataset),
            node_color=GRAPH_SECONDARY[st.context.theme.type or "light"],
            highlight=highlight,
            positions=analysis.positions(graph, filters=filters, limit=graph_limit)
            if analysis
            else None,
        ),
        key="discovery_graph",
        config={"scrollZoom": True, "displaylogo": False},
    )
    _render_pair_picker(
        dataset, shown, "그래프에서 분석할 관계", _GRAPH_PAIR, filters, workspace
    )

    st.subheader("빈발 조합 결과")
    st.dataframe(
        [
            {
                "트로프 A": trope_label(dataset, pair.trope_a),
                "트로프 B": trope_label(dataset, pair.trope_b),
                "동시 등장 수": pair.cooccurrence_count,
                SUPPORT: pair.support,
                LIFT: pair.lift,
            }
            for pair in result.pairs
        ],
        hide_index=True,
        column_config={
            SUPPORT: st.column_config.NumberColumn(format="percent"),
            LIFT: st.column_config.NumberColumn(format="%.3f"),
        },
    )
    _render_pair_picker(
        dataset, result.pairs, "연관성을 분석할 조합", _PAIR, filters, workspace
    )


def _render_pair_picker(
    dataset: Dataset,
    pairs: tuple[FrequentPair, ...],
    label: str,
    key: str,
    filters: AnalysisFilters,
    workspace: Workspace,
) -> None:
    labels = [
        f"{index + 1}. {trope_label(dataset, pair.trope_a)} + {trope_label(dataset, pair.trope_b)}"
        for index, pair in enumerate(pairs)
    ]
    selection = st.selectbox(
        label,
        range(len(pairs)),
        index=None,
        format_func=labels.__getitem__,
        key=key,
    )
    st.button(
        "연관성 분석에 적용",
        key=f"{key}_apply",
        disabled=selection is None,
        on_click=_apply_pair,
        args=(dataset, pairs, key, filters, workspace),
    )
