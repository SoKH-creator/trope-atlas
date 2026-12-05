from collections import Counter
from collections.abc import Collection

import streamlit as st

from trope_atlas.analysis import AnalysisFilters, ExpansionSort, analyze_expansion
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Character, Dataset
from trope_atlas.data.search import (
    PAGE_SIZE,
    get_character_detail,
    get_evidence_characters,
)
from trope_atlas.ui.labels import character_label, trope_label, work_label
from trope_atlas.ui.resources import CONFIDENCE, LIFT, MEDIA, SUPPORT

_EVIDENCE_OPEN = "evidence_open"
_EVIDENCE_EXTRA = "evidence_extra"
EXPANSION_APPLIED = "expansion_applied"
_EVIDENCE_CONTEXT = "evidence_context"
_EVIDENCE_PAGE = "evidence_page"
_EVIDENCE_SELECTION = "evidence_selection"
_EVIDENCE_DETAIL_PAGE = "evidence_detail_page"
_EXPANSION_SORT = "expansion_sort"
_EXPANSION_CANDIDATE = "expansion_candidate"
_EXPANSION_LIMIT = 50
_SORT_LABELS: dict[ExpansionSort, str] = {
    "lift": LIFT,
    "count": "동시 등장 수",
    "confidence": CONFIDENCE,
}


def _clear(*keys: str) -> None:
    for key in keys:
        st.session_state.pop(key, None)


def reset_evidence(*, keep_expansion: bool = False) -> None:
    if not keep_expansion:
        reset_expansion()
    _clear(
        _EVIDENCE_OPEN,
        _EVIDENCE_CONTEXT,
        _EVIDENCE_PAGE,
        _EVIDENCE_SELECTION,
        _EVIDENCE_DETAIL_PAGE,
    )


def reset_expansion() -> None:
    _clear(_EVIDENCE_EXTRA, EXPANSION_APPLIED, _EXPANSION_SORT, _EXPANSION_CANDIDATE)


def retain_expansion_selection(valid: Collection[str]) -> bool:
    previous = st.session_state.get(_EVIDENCE_EXTRA, [])
    retained = [key for key in previous if key in valid]
    if retained != previous:
        st.session_state[_EVIDENCE_EXTRA] = retained
        return True
    return False


def _offset(key: str) -> int:
    return (st.session_state.get(key, 1) - 1) * PAGE_SIZE


def _page_input(label: str, total: int, key: str, *reset_keys: str) -> None:
    if total > PAGE_SIZE:
        st.number_input(
            label,
            min_value=1,
            max_value=(total + PAGE_SIZE - 1) // PAGE_SIZE,
            step=1,
            key=key,
            on_change=_clear,
            args=reset_keys,
        )


def _character_row(dataset: Dataset, character: Character) -> dict[str, str]:
    return {
        "캐릭터": character_label(dataset, character),
        "작품": work_label(dataset, character.work_key),
        "매체": MEDIA[character.medium],
    }


def _character_label(dataset: Dataset, character: Character) -> str:
    return f"{character_label(dataset, character)} · {work_label(dataset, character.work_key)}"


def _render_character_detail(
    dataset: Dataset, char_id: str, page_key: str, page_label: str
) -> None:
    detail = get_character_detail(dataset, char_id, offset=_offset(page_key))
    if detail is None:
        return
    st.dataframe([_character_row(dataset, detail.character)], hide_index=True)
    st.caption(
        f"{_character_label(dataset, detail.character)} · 보유 트로프 {detail.tropes.total:,}개"
    )
    _page_input(page_label, detail.tropes.total, page_key)
    if detail.tropes.items:
        st.dataframe(
            [
                {
                    "트로프": trope_label(
                        dataset, dataset.trope_ids[detail.character.source_id, name]
                    )
                }
                for name in detail.tropes.items
            ],
            hide_index=True,
        )


def apply_expansion() -> None:
    st.session_state[EXPANSION_APPLIED] = tuple(
        st.session_state.get(_EVIDENCE_EXTRA, ())
    )


def _add_candidate() -> None:
    candidate = st.session_state.pop(_EXPANSION_CANDIDATE, None)
    if candidate is not None:
        applied = st.session_state.get(_EVIDENCE_EXTRA, ())
        selection = tuple(dict.fromkeys((*applied, candidate)))
        st.session_state[_EVIDENCE_EXTRA] = list(selection)


def render_expansion_controls(
    dataset: Dataset,
    tropes: list[str],
    pair: tuple[str | None, ...],
    *,
    pair_applied: bool,
) -> None:
    labels = {key: trope_label(dataset, key) for key in tropes}
    additional = st.multiselect(
        "조합 확장 · 추가 트로프 선택",
        [trope for trope in tropes if trope not in pair],
        format_func=labels.__getitem__,
        key=_EVIDENCE_EXTRA,
        disabled=any(key is None for key in pair),
    )
    applied = tuple(
        key
        for key in st.session_state.get(EXPANSION_APPLIED, ())
        if key in labels and key not in pair
    )
    st.button(
        "확장 조합 적용",
        on_click=apply_expansion,
        key="expansion_apply",
        disabled=not pair_applied or tuple(additional) == applied,
    )
    if tuple(additional) != applied:
        st.info("확장 조합에 미적용 변경이 있습니다.")


def render_expansion(
    dataset: Dataset,
    pair: tuple[str, ...],
    tropes: list[str],
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    analysis: StoreAnalysis | None = None,
    allow_add: bool = True,
    candidate_limit: int = _EXPANSION_LIMIT,
    on_candidate=None,
) -> tuple[str, ...]:
    st.subheader("조합 확장")
    labels = {key: trope_label(dataset, key) for key in tropes}
    applied = tuple(
        key
        for key in st.session_state.get(EXPANSION_APPLIED, ())
        if allow_add and key in labels and key not in pair
    )
    selected = (*pair, *applied)
    sort_by = st.selectbox(
        "후보 정렬",
        list(_SORT_LABELS),
        format_func=_SORT_LABELS.__getitem__,
        key=_EXPANSION_SORT,
    )
    result = (
        analysis.expansion(selected, filters=filters, sort_by=sort_by)
        if analysis
        else analyze_expansion(
            dataset,
            selected,
            scope=scope,
            min_cooccurrence=filters.min_cooccurrence,
            sort_by=sort_by,
        )
    )
    st.text("현재 조합  " + " + ".join(map(labels.__getitem__, selected)))
    st.caption(f"확장 조합 일치 캐릭터 {result.matching_count:,}명")
    if not result.candidates:
        st.info("현재 조합과 필터에 해당하는 추가 후보가 없습니다.")
        return selected

    total = len(result.candidates)
    if on_candidate and total > candidate_limit:
        page = st.number_input(
            "후보 페이지",
            1,
            (total + candidate_limit - 1) // candidate_limit,
            key="dg_manual_candidate_page",
        )
    else:
        page = 1
    offset = (page - 1) * candidate_limit
    top = result.candidates[offset : offset + candidate_limit]
    st.caption(f"후보 {total:,}개 중 {offset + 1:,}–{offset + len(top):,} 표시")
    st.dataframe(
        [
            {
                "트로프": trope_label(dataset, candidate.trope),
                "동시 등장 수": candidate.count,
                SUPPORT: candidate.support,
                CONFIDENCE: candidate.confidence,
                LIFT: candidate.lift,
            }
            for candidate in top
        ],
        hide_index=True,
        column_config={
            SUPPORT: st.column_config.NumberColumn(format="percent"),
            CONFIDENCE: st.column_config.NumberColumn(format="percent"),
            LIFT: st.column_config.NumberColumn(format="%.3f"),
        },
    )
    if not allow_add and on_candidate is None:
        return selected
    candidate = st.selectbox(
        "추가할 후보",
        [dataset.stable_trope_id(item.trope) for item in top],
        format_func=labels.__getitem__,
        index=None,
        key=_EXPANSION_CANDIDATE if on_candidate is None else "dg_manual_candidate",
    )
    st.button(
        "후보 추가", disabled=candidate is None, on_click=on_candidate or _add_candidate
    )
    return selected


def render_evidence(
    dataset: Dataset,
    selected: tuple[str, ...],
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
) -> None:
    st.subheader("근거 캐릭터·작품")
    if not st.checkbox("근거 캐릭터 보기", key=_EVIDENCE_OPEN):
        _clear(
            _EVIDENCE_CONTEXT,
            _EVIDENCE_PAGE,
            _EVIDENCE_SELECTION,
            _EVIDENCE_DETAIL_PAGE,
        )
        return

    context = (
        frozenset(selected),
        filters.medium,
        frozenset(filters.works),
        filters.work_keys,
    )
    if st.session_state.get(_EVIDENCE_CONTEXT) != context:
        _clear(_EVIDENCE_PAGE, _EVIDENCE_SELECTION, _EVIDENCE_DETAIL_PAGE)
        st.session_state[_EVIDENCE_CONTEXT] = context

    st.caption("근거 목록에는 현재 확장 조합을 모두 만족하는 캐릭터가 표시됩니다.")
    page = get_evidence_characters(
        dataset, selected, scope=scope, offset=_offset(_EVIDENCE_PAGE)
    )
    st.caption(f"근거 캐릭터 전체 일치 {page.total:,}명")
    if len(selected) > 2 and not filters.meets_minimum(page.total):
        st.info(
            f"근거 조합은 최소 동시 등장 수 {filters.min_cooccurrence:,}건 미만입니다."
        )
    if not page.total:
        st.info("조건을 모두 만족하는 캐릭터가 없습니다.")
        return
    _page_input(
        "근거 캐릭터 페이지",
        page.total,
        _EVIDENCE_PAGE,
        _EVIDENCE_SELECTION,
        _EVIDENCE_DETAIL_PAGE,
    )
    st.dataframe(
        [_character_row(dataset, character) for character in page.items],
        hide_index=True,
    )
    base_labels = {
        character.char_id: _character_label(dataset, character)
        for character in page.items
    }
    counts = Counter(base_labels.values())
    choices = {
        key: f"{label} · 동명 {index}" if counts[label] > 1 else label
        for index, (key, label) in enumerate(base_labels.items(), start=1)
    }
    char_id = st.selectbox(
        "근거 캐릭터 상세 보기",
        choices,
        index=None,
        format_func=choices.__getitem__,
        key=_EVIDENCE_SELECTION,
        on_change=_clear,
        args=(_EVIDENCE_DETAIL_PAGE,),
    )
    if char_id is not None:
        _render_character_detail(
            dataset, char_id, _EVIDENCE_DETAIL_PAGE, "보유 트로프 페이지"
        )
