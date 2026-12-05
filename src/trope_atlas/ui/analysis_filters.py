from collections import Counter
from collections.abc import Collection, Iterable

import streamlit as st

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.data import Dataset, Medium, WorkKey
from trope_atlas.ui.labels import work_label
from trope_atlas.ui.resources import MEDIA

_MEDIUM = "analysis_medium"
_WORKS = "analysis_works"
DEFAULT_CANDIDATE_MINIMUM = 5
_MINIMUM = "analysis_min_cooccurrence"


def reset_analysis_filters(*, keep_works: bool = False) -> None:
    for key in (_MEDIUM, _MINIMUM):
        st.session_state.pop(key, None)
    if not keep_works:
        st.session_state.pop(_WORKS, None)


def work_labels(dataset: Dataset, keys: Iterable[WorkKey]) -> dict[WorkKey, str]:
    labels = {key: f"{MEDIA[key.medium]} · {work_label(dataset, key)}" for key in keys}
    counts = Counter(labels.values())
    return {
        key: f"{label} · {dataset.characters[next(iter(dataset.work_key_to_characters[key]))].source_id}"
        if counts[label] > 1
        else label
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


def reset_filter_draft(prefix: str) -> None:
    for key, value in (
        ("medium", None),
        ("works", []),
        ("minimum", DEFAULT_CANDIDATE_MINIMUM),
    ):
        st.session_state[prefix + key] = value


def render_scope_filters(
    dataset: Dataset,
    *,
    prefix: str,
    defaults: AnalysisFilters,
) -> tuple[Medium | None, tuple[WorkKey, ...] | None]:
    medium_column, work_column = st.columns(2)
    media: tuple[Medium | None, ...] = (None, "animated", "live")
    if dataset.medium_to_characters.get("unknown"):
        media += ("unknown",)
    medium = medium_column.radio(
        "매체",
        media,
        index=media.index(defaults.medium) if defaults.medium in media else 0,
        format_func=MEDIA.__getitem__,
        horizontal=True,
        key=prefix + "medium",
    )
    labels = work_labels(
        dataset, (key for key in dataset.work_titles if medium in (None, key.medium))
    )
    work_widget = prefix + "works"
    retain_work_selection(work_widget, labels)
    selected = work_column.multiselect(
        "작품",
        tuple(labels),
        format_func=labels.__getitem__,
        key=work_widget,
        default=[key for key in defaults.work_keys or () if key in labels],
        placeholder="작품명 검색 · 미선택 시 모든 작품",
    )
    return medium, tuple(selected) if selected or defaults.work_keys == () else None


def render_candidate_minimum(prefix: str, default: int, *, in_details: bool) -> int:
    settings = st.expander("세부 설정") if in_details else st.container()
    if in_details:
        settings.caption(
            "함께 등장한 캐릭터 수가 너무 적은 조합을 후보 목록에서 제외합니다."
        )
    return settings.number_input(
        "최소 등장 캐릭터 수",
        min_value=1,
        step=1,
        value=default,
        key=prefix + "minimum",
    )
