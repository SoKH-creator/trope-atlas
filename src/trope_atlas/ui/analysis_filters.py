from collections import Counter
from collections.abc import Collection, Iterable

import streamlit as st

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.data import Dataset, Medium, WorkKey

_MEDIUM = "analysis_medium"
_WORKS = "analysis_works"
_MINIMUM = "analysis_min_cooccurrence"
_LABELS: dict[Medium | None, str] = {
    None: "전체",
    "animated": "Animated",
    "live": "Live",
    "unknown": "Unknown",
}


def reset_analysis_filters(*, keep_works: bool = False) -> None:
    for key in (_MEDIUM, _MINIMUM):
        st.session_state.pop(key, None)
    if not keep_works:
        st.session_state.pop(_WORKS, None)


def work_labels(dataset: Dataset, keys: Iterable[WorkKey]) -> dict[WorkKey, str]:
    labels = {key: f"{key.medium} · {dataset.work_titles[key]}" for key in keys}
    counts = Counter(labels.values())
    return {
        key: f"{label} ({key.work_id})" if counts[label] > 1 else label
        for key, label in sorted(labels.items(), key=lambda item: (item[1], item[0]))
    }


def retain_work_selection(
    state_key: str, valid: Collection[WorkKey], *, persist: bool = False
) -> None:
    previous = st.session_state.get(state_key, [])
    retained = [key for key in previous if isinstance(key, WorkKey) and key in valid]
    if retained != previous:
        st.caption("현재 범위에 없는 작품을 해제했습니다.")
    if retained != previous or (persist and state_key in st.session_state):
        st.session_state[state_key] = retained


def render_analysis_filters(dataset: Dataset) -> AnalysisFilters:
    st.subheader("분석 필터")
    st.button("분석 필터 초기화", on_click=reset_analysis_filters)
    media: tuple[Medium | None, ...] = (None, "animated", "live")
    if dataset.medium_to_characters.get("unknown"):
        media += ("unknown",)
    medium = st.radio(
        "매체", media, format_func=_LABELS.__getitem__, horizontal=True, key=_MEDIUM
    )
    labels = work_labels(
        dataset, (key for key in dataset.work_titles if medium in (None, key.medium))
    )
    retain_work_selection(_WORKS, labels)
    selected = st.multiselect(
        "작품",
        tuple(labels),
        format_func=labels.__getitem__,
        key=_WORKS,
        placeholder="작품명 검색 · 미선택 시 모든 작품",
    )
    minimum = st.number_input("최소 동시 등장 수", min_value=1, step=1, key=_MINIMUM)
    return AnalysisFilters(
        medium, min_cooccurrence=minimum, work_keys=tuple(selected) or None
    )
