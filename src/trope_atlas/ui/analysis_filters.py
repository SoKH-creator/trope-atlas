import streamlit as st

from trope_atlas.analysis import AnalysisFilters, available_works
from trope_atlas.data import Dataset, Medium

_MEDIUM = "analysis_medium"
_WORKS = "analysis_works"
_MINIMUM = "analysis_min_cooccurrence"
_LABELS: dict[Medium | None, str] = {
    None: "전체",
    "animated": "Animated",
    "live": "Live",
    "unknown": "Unknown",
}


def reset_analysis_filters() -> None:
    for key in (_MEDIUM, _WORKS, _MINIMUM):
        st.session_state.pop(key, None)


def render_analysis_filters(dataset: Dataset) -> AnalysisFilters:
    st.subheader("분석 필터")
    st.button("분석 필터 초기화", on_click=reset_analysis_filters)
    media: tuple[Medium | None, ...] = (None, "animated", "live")
    if dataset.medium_to_characters.get("unknown"):
        media += ("unknown",)
    medium = st.radio(
        "매체", media, format_func=_LABELS.__getitem__, horizontal=True, key=_MEDIUM
    )
    works = available_works(dataset, medium)
    valid_works = set(works)
    previous = st.session_state.get(_WORKS, [])
    retained = [work for work in previous if work in valid_works]
    if retained != previous:
        st.session_state[_WORKS] = retained
        st.caption("선택한 매체에 없는 작품을 해제했습니다.")
    selected = st.multiselect(
        "작품",
        works,
        key=_WORKS,
        placeholder="작품명 검색 · 미선택 시 모든 작품",
    )
    minimum = st.number_input("최소 동시 등장 수", min_value=1, step=1, key=_MINIMUM)
    return AnalysisFilters(medium, tuple(selected), minimum)
