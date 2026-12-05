from collections import Counter
from collections.abc import Collection
from html import escape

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
from trope_atlas.ui.pagination import render_page_numbers
from trope_atlas.ui.resources import CONFIDENCE, LIFT, MEDIA, SUPPORT

_EVIDENCE_OPEN = "evidence_open"
_EVIDENCE_EXTRA = "evidence_extra"
EXPANSION_APPLIED = "expansion_applied"
_EVIDENCE_CONTEXT = "evidence_context"
_EVIDENCE_PAGE = "evidence_page"
_EVIDENCE_SELECTION = "evidence_selection"
_EVIDENCE_DETAIL_PAGE = "evidence_detail_page"
_EXPANSION_SORT = "expansion_sort"
_EXPANSION_RESULTS = "expansion_results"
_EXPANSION_PAGES = "expansion_pages"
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
    _clear(
        _EVIDENCE_EXTRA,
        EXPANSION_APPLIED,
        _EXPANSION_SORT,
        _EXPANSION_RESULTS,
        _EXPANSION_PAGES,
    )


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


def _toggle_candidate(widget_key: str, candidate: str, limit: int | None) -> None:
    draft = list(st.session_state.get(widget_key, ()))
    if candidate in draft:
        draft.remove(candidate)
    elif limit is None or len(draft) < limit:
        draft.append(candidate)
    st.session_state[widget_key] = draft


def render_expansion_controls(
    dataset: Dataset, tropes: list[str], pair: tuple[str | None, ...]
) -> None:
    labels = {key: trope_label(dataset, key) for key in tropes}
    st.multiselect(
        "조합 확장 트로프 선택",
        [trope for trope in tropes if trope not in pair],
        format_func=labels.__getitem__,
        key=_EVIDENCE_EXTRA,
        placeholder="항목을 선택하세요",
        disabled=any(key is None for key in pair),
    )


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
    draft_widget: str = _EVIDENCE_EXTRA,
    draft_limit: int | None = None,
    excluded: Collection[str] = (),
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
    cache = st.session_state.setdefault(_EXPANSION_RESULTS, {})
    context = (selected, filters, sort_by, analysis.fingerprint if analysis else None)
    previous = cache.get(draft_widget)
    if previous is not None and previous[0] is dataset and previous[1] == context:
        result = previous[2]
    else:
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
        cache[draft_widget] = (dataset, context, result)
    st.text("현재 조합  " + " + ".join(map(labels.__getitem__, selected)))
    st.caption(f"확장 조합 일치 캐릭터 {result.matching_count:,}명")
    if not result.candidates:
        st.info("현재 조합과 필터에 해당하는 추가 후보가 없습니다.")
        return selected

    candidates = [
        (dataset.stable_trope_id(item.trope), item) for item in result.candidates
    ]
    total = len(candidates)
    pages = (total + candidate_limit - 1) // candidate_limit
    page_state = st.session_state.setdefault(_EXPANSION_PAGES, {})
    page_name = f"candidates_{draft_widget}"
    page = min(page_state.get(page_name, 1), pages)
    offset = (page - 1) * candidate_limit
    top = candidates[offset : offset + candidate_limit]
    draft = st.session_state.get(draft_widget, ())
    st.caption(
        "후보를 클릭하여 조합에 추가하거나 제거할 수 있습니다. 분석 실행 시 반영됩니다."
    )
    st.caption(f"후보 {total:,}개 중 {offset + 1:,}–{offset + len(top):,} 표시")
    render_page_numbers(page_state, page_name, page, pages, "top")
    headings = "".join(
        f"<span>{escape(label)}</span>"
        for label in ("선택 · 트로프", "동시 등장 수", SUPPORT, CONFIDENCE, LIFT)
    )
    st.html(f'<div class="ta-candidate-heading">{headings}</div>')
    with st.container(key="ta_candidate_list"):
        for stable_id, item in top:
            checked = stable_id in draft
            state = "selected" if checked else "clear"
            values = (
                f"{item.count:,}",
                f"{item.support:.2%}",
                f"{item.confidence:.2%}",
                f"{item.lift:.3f}",
            )
            stats = "".join(f"<span>{value}</span>" for value in values)
            with st.container(key=f"ta_candidate_{state}_{draft_widget}_{stable_id}"):
                st.button(
                    f"{'☑' if checked else '☐'}  {labels[stable_id]}",
                    key=f"candidate_{draft_widget}_{stable_id}",
                    on_click=_toggle_candidate,
                    args=(draft_widget, stable_id, draft_limit),
                    disabled=stable_id in excluded
                    or (
                        draft_limit is not None
                        and len(draft) >= draft_limit
                        and not checked
                    ),
                    width="stretch",
                )
                st.html(f'<div class="ta-candidate-stats">{stats}</div>')
    render_page_numbers(page_state, page_name, page, pages, "bottom")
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
        placeholder="항목을 선택하세요",
        format_func=choices.__getitem__,
        key=_EVIDENCE_SELECTION,
        on_change=_clear,
        args=(_EVIDENCE_DETAIL_PAGE,),
    )
    if char_id is not None:
        _render_character_detail(
            dataset, char_id, _EVIDENCE_DETAIL_PAGE, "보유 트로프 페이지"
        )
