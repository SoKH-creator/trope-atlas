import streamlit as st

from trope_atlas.analysis import AnalysisFilters, FrequentPair, FrequentPairSort
from trope_atlas.analysis.frequent_pairs import analyze_frequent_pairs
from trope_atlas.data import Dataset
from trope_atlas.ui.explorer import reset_evidence

_RESULT = "discovery_result"
_PAIR = "discovery_pair"
_SUPPORT = "discovery_support"
_SORT = "discovery_sort"
_LIMIT = "discovery_limit"
_SORT_LABELS: dict[FrequentPairSort, str] = {
    "count": "Count",
    "support": "Support",
    "lift": "Lift",
}


def reset_discovery() -> None:
    for key in (_RESULT, _PAIR, _SUPPORT, _SORT, _LIMIT):
        st.session_state.pop(key, None)


def _apply_pair(pairs: tuple[FrequentPair, ...]) -> None:
    index = st.session_state.get(_PAIR)
    if index is not None:
        pair = pairs[index]
        st.session_state["trope_a"] = pair.trope_a
        st.session_state["trope_b"] = pair.trope_b
        reset_evidence()


def render_discovery(
    dataset: Dataset, filters: AnalysisFilters, scope: frozenset[str] | None
) -> None:
    st.header("빈발 트로프 조합 탐색")
    count = len(dataset.characters) if scope is None else len(scope)
    st.caption(f"현재 분석 범위 캐릭터 수 {count:,}명")
    st.caption(
        "Lift는 독립 가정 대비 동시 등장 강도입니다. "
        "Lift만으로 인과관계나 통계적 유의성을 판단할 수 없습니다."
    )
    if not count:
        st.session_state.pop(_RESULT, None)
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
        filters.medium,
        frozenset(filters.works),
        filters.min_cooccurrence,
        support_percent,
        sort_by,
        limit,
    )
    cached = st.session_state.get(_RESULT)
    if cached is not None and cached[0] != context:
        st.session_state.pop(_RESULT)
        st.session_state.pop(_PAIR, None)
        cached = None

    if st.button("빈발 조합 탐색", key="discovery_run"):
        st.session_state.pop(_PAIR, None)
        with st.spinner("빈발 트로프 조합을 계산하는 중…"):
            result = analyze_frequent_pairs(
                dataset,
                scope=scope,
                min_cooccurrence=filters.min_cooccurrence,
                min_support=support_percent / 100,
                sort_by=sort_by,
                limit=limit,
            )
        cached = st.session_state[_RESULT] = (context, result)
    if cached is None:
        st.caption("빈발 조합 탐색 버튼을 눌러 계산하세요.")
        return

    result = cached[1]
    if not result.pairs:
        st.info("현재 범위와 조건에 해당하는 트로프 조합이 없습니다.")
        return
    st.dataframe(
        [
            {
                "트로프 A": pair.trope_a,
                "트로프 B": pair.trope_b,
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
    choices = [f"{pair.trope_a} + {pair.trope_b}" for pair in result.pairs]
    selection = st.selectbox(
        "연관성을 분석할 조합",
        range(len(choices)),
        index=None,
        format_func=lambda index: f"{index + 1}. {choices[index]}",
        key=_PAIR,
    )
    st.button(
        "연관성 분석에 적용",
        disabled=selection is None,
        on_click=_apply_pair,
        args=(result.pairs,),
    )
