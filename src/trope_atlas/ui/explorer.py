from collections import Counter
from collections.abc import Collection

import streamlit as st

from trope_atlas.analysis import AnalysisFilters, analyze_expansion
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Character, DataLoadError, Dataset
from trope_atlas.data.search import (
    PAGE_SIZE,
    get_character_detail,
    get_evidence_characters,
)
from trope_atlas.ui.labels import character_label, trope_label, work_label
from trope_atlas.ui.pagination import render_page_numbers
from trope_atlas.ui.resources import EXPANSION_DRAFT_GUIDANCE, LIFT, MEDIA, SUPPORT
from trope_atlas.ui.result_table import (
    ordered_rows,
    page_slice,
    render_selectable_results,
    render_sort_headers,
)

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
_EVIDENCE_RESULTS = "evidence_results"
_EVIDENCE_PAGES = "evidence_pages"
_TABLE_SORTS = "dg_explorer_sorts"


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
        _EVIDENCE_RESULTS,
        _EVIDENCE_PAGES,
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


def _character_row(dataset: Dataset, character: Character) -> dict[str, str]:
    return {
        "캐릭터": character_label(dataset, character),
        "작품": work_label(dataset, character.work_key),
        "매체": MEDIA[character.medium],
    }


def _character_label(dataset: Dataset, character: Character) -> str:
    return f"{character_label(dataset, character)} · {work_label(dataset, character.work_key)}"


def _render_character_detail(dataset: Dataset, char_id: str, page_key: str) -> None:
    pages = st.session_state.setdefault(_EVIDENCE_PAGES, {})
    detail = get_character_detail(
        dataset, char_id, offset=(pages.get(page_key, 1) - 1) * PAGE_SIZE
    )
    if detail is None:
        return
    st.dataframe([_character_row(dataset, detail.character)], hide_index=True)
    st.caption(
        f"{_character_label(dataset, detail.character)} · 보유 트로프 {detail.tropes.total:,}개"
    )
    render_page_numbers(
        pages,
        page_key,
        pages.get(page_key, 1),
        (detail.tropes.total + PAGE_SIZE - 1) // PAGE_SIZE,
        "top",
    )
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
    summary,
    analysis: StoreAnalysis | None = None,
    allow_add: bool = True,
    candidate_limit: int = _EXPANSION_LIMIT,
    draft_widget: str = _EVIDENCE_EXTRA,
    draft_limit: int | None = None,
    excluded: Collection[str] = (),
    base_count: int | None = None,
) -> tuple[str, ...]:
    st.subheader("추가할 트로프 찾기")
    labels = {key: trope_label(dataset, key) for key in tropes}
    applied = tuple(
        key
        for key in st.session_state.get(EXPANSION_APPLIED, ())
        if allow_add and key in labels and key not in pair
    )
    selected = (*pair, *applied)
    cache = st.session_state.setdefault(_EXPANSION_RESULTS, {})
    context = (selected, filters, analysis.fingerprint if analysis else None)
    previous = cache.get(draft_widget)
    if previous is not None and previous[0] is dataset and previous[1] == context:
        result = previous[2]
    else:
        result = (
            analysis.expansion(selected, filters=filters)
            if analysis
            else analyze_expansion(
                dataset,
                selected,
                scope=scope,
                min_cooccurrence=filters.min_cooccurrence,
            )
        )
        cache[draft_widget] = (dataset, context, result)
    with summary:
        st.subheader(f"적용한 조건에 맞는 캐릭터 {result.matching_count:,}명")
        st.text(" + ".join(map(labels.__getitem__, selected)))
        if base_count is not None and len(selected) > 2:
            st.caption(
                f"기본 두 조건에 맞는 {base_count:,}명 중 "
                f"{len(selected)}개 조건을 모두 만족하는 캐릭터입니다."
            )
    if not result.candidates:
        st.info("현재 조합과 필터에 해당하는 추가 후보가 없습니다.")
        return selected

    validate = analysis.validate if analysis else dataset.require_current_permission
    _render_expansion_page(
        dataset,
        result,
        labels,
        candidate_limit,
        draft_widget,
        draft_limit,
        excluded,
        validate,
    )
    return selected


@st.fragment
def _render_expansion_page(
    dataset,
    result,
    labels,
    candidate_limit,
    draft_widget,
    draft_limit,
    excluded,
    validate,
):
    validate_panel(validate)
    candidates = [
        (dataset.stable_trope_id(item.trope), item) for item in result.candidates
    ]
    total = len(candidates)
    page_state = st.session_state.setdefault(_EXPANSION_PAGES, {})
    sorts = st.session_state.setdefault(_TABLE_SORTS, {})
    page_name = f"candidates_{draft_widget}"
    columns = (
        ("선택 · 트로프", lambda row: labels[row[0]].casefold(), False),
        ("동시 등장 수", lambda row: row[1].count, True),
        (SUPPORT, lambda row: row[1].support, True),
        ("조건부 비율", lambda row: row[1].confidence, True),
        (LIFT, lambda row: row[1].lift, True),
    )
    ordered = ordered_rows(
        candidates, columns, lambda row: row[0], sorts.get(page_name)
    )
    top, page, pages = page_slice(ordered, page_state, page_name, candidate_limit)
    offset = (page - 1) * candidate_limit
    draft = st.session_state.get(draft_widget, ())
    st.caption(EXPANSION_DRAFT_GUIDANCE)
    st.caption(f"후보 {total:,}개 중 {offset + 1:,}–{offset + len(top):,} 표시")
    render_page_numbers(page_state, page_name, page, pages, "top")
    render_sort_headers(
        columns,
        sorts,
        page_state,
        page_name,
        (40, 15, 14, 15, 16),
        help_text={
            "조건부 비율": "현재 적용 조합을 보유한 캐릭터 중 후보 트로프를 보유한 비율"
        },
    )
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
                changed = st.button(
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
                if changed:
                    # The draft multiselect and edit notice live outside this fragment.
                    st.rerun()
    render_page_numbers(page_state, page_name, page, pages, "bottom")
    validate_panel(validate)


@st.fragment
def render_evidence(
    dataset: Dataset,
    selected: tuple[str, ...],
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    name: str = "evidence",
    open_character=None,
    validate=None,
) -> None:
    validate_panel(validate)
    if name == "automatic_evidence":
        st.subheader("등장 캐릭터·작품")
    open_key = _EVIDENCE_OPEN if name == "evidence" else f"dg_{name}_open"
    if not st.checkbox("해당 캐릭터 보기", key=open_key):
        return

    context = (
        frozenset(selected),
        filters.medium,
        frozenset(filters.works),
        filters.work_keys,
    )
    cache = st.session_state.setdefault(_EVIDENCE_RESULTS, {})
    pages = st.session_state.setdefault(_EVIDENCE_PAGES, {})
    selection = st.session_state.setdefault(_EVIDENCE_SELECTION, {})
    previous = cache.get(name)
    if previous is not None and previous[0] is dataset and previous[1] == context:
        matches = previous[2]
    else:
        matches = get_evidence_characters(
            dataset,
            selected,
            scope=scope,
            limit=max(1, len(dataset.characters)),
        )
        cache[name] = (dataset, context, matches)
        pages[name] = 1
        pages.pop(f"{name}_detail", None)
    if name == "automatic_evidence":
        st.caption(f"해당 캐릭터 전체 일치 {matches.total:,}명")
    if len(selected) > 2 and not filters.meets_minimum(matches.total):
        st.info(
            f"선택 조합은 최소 동시 등장 수 {filters.min_cooccurrence:,}건 미만입니다."
        )
    labels = {
        character.internal_id: _character_row(dataset, character)
        for character in matches.items
    }
    duplicate_labels = Counter(tuple(row.values()) for row in labels.values())
    indices = Counter()

    def row_values(character):
        row = labels[character.internal_id]
        label, work, medium = row.values()
        if duplicate_labels[(label, work, medium)] > 1:
            label = f"{label} · 동명 {indices[character.internal_id]}"
        return label, work, medium

    occurrences = Counter()
    for key, row in labels.items():
        signature = tuple(row.values())
        if duplicate_labels[signature] > 1:
            occurrences[signature] += 1
            indices[key] = occurrences[signature]
    columns = tuple(
        (
            title,
            lambda row, title=title: labels[row.internal_id][title].casefold(),
            False,
        )
        for title in ("캐릭터", "작품", "매체")
    )
    chosen = render_selectable_results(
        matches.items,
        columns,
        lambda row: row.internal_id,
        row_values,
        name=name,
        size=PAGE_SIZE,
        sorts=st.session_state.setdefault(_TABLE_SORTS, {}),
        pages=pages,
        selections=selection,
        widths=(2, 2, 1),
        search_text=lambda row: " ".join(labels[row.internal_id].values()),
    )
    if not matches.total:
        st.info("조건을 모두 만족하는 캐릭터가 없습니다.")
    elif chosen is None:
        st.info("목록에서 항목을 선택하세요.")
    else:
        detail_key = f"{name}_detail"
        if st.session_state.get(f"dg_{name}_detail_id") != chosen:
            pages[detail_key] = 1
            st.session_state[f"dg_{name}_detail_id"] = chosen
        _render_character_detail(
            dataset, dataset.resolve_character_id(chosen), detail_key
        )
        if open_character is not None and st.button(
            "캐릭터 상세 보기",
            key=f"dg_{name}_open_character",
        ):
            open_character(chosen)
            st.rerun()
    validate_panel(validate)


def validate_panel(validate) -> None:
    if validate is None:
        return
    try:
        validate()
    except (OSError, DataLoadError, RuntimeError):
        # The app-level loader handles invalid or replaced snapshots.
        st.rerun()
