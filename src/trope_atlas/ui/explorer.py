from collections.abc import Collection

import streamlit as st

from trope_atlas.analysis import AnalysisFilters, ExpansionSort, analyze_expansion
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Character, DataLoadError, Dataset
from trope_atlas.data.metadata import MetadataRepository
from trope_atlas.data.search import (
    PAGE_SIZE,
    get_character_detail,
    get_evidence_characters,
    get_group_detail,
    search_characters,
    search_groups,
    search_tropes,
)

_KIND = "explorer_kind"
_QUERY = "explorer_query"
_RESULT_PAGE = "explorer_result_page"
_SELECTION = "explorer_selection"
_DETAIL_PAGE = "explorer_detail_page"
_EVIDENCE_OPEN = "evidence_open"
_EVIDENCE_EXTRA = "evidence_extra"
_EVIDENCE_CONTEXT = "evidence_context"
_EVIDENCE_PAGE = "evidence_page"
_EVIDENCE_SELECTION = "evidence_selection"
_EVIDENCE_DETAIL_PAGE = "evidence_detail_page"
_EXPANSION_SORT = "expansion_sort"
_EXPANSION_CANDIDATE = "expansion_candidate"
_EXPANSION_LIMIT = 50
_SORT_LABELS: dict[ExpansionSort, str] = {
    "lift": "Lift",
    "count": "동시 등장 수",
    "confidence": "Confidence",
}


def _clear(*keys: str) -> None:
    for key in keys:
        st.session_state.pop(key, None)


def reset_explorer() -> None:
    _clear(_KIND, _QUERY, _RESULT_PAGE, _SELECTION, _DETAIL_PAGE)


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
    _clear(_EVIDENCE_EXTRA, _EXPANSION_SORT, _EXPANSION_CANDIDATE)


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


def _character_row(character: Character) -> dict[str, str]:
    return {
        "캐릭터": character.char_name,
        "작품": character.work,
        "매체": character.medium,
        "ID": character.char_id,
    }


def _character_label(character: Character) -> str:
    return f"{character.char_name} · {character.work} [{character.char_id}]"


def _render_character_detail(
    dataset: Dataset, char_id: str, page_key: str, page_label: str
) -> None:
    detail = get_character_detail(dataset, char_id, offset=_offset(page_key))
    if detail is None:
        return
    st.dataframe([_character_row(detail.character)], hide_index=True)
    st.caption(
        f"{_character_label(detail.character)} · 보유 트로프 {detail.tropes.total:,}개"
    )
    _page_input(page_label, detail.tropes.total, page_key)
    if detail.tropes.items:
        st.dataframe(
            [{"트로프": name} for name in detail.tropes.items], hide_index=True
        )


def _add_candidate() -> None:
    candidate = st.session_state.pop(_EXPANSION_CANDIDATE, None)
    additional = st.session_state.get(_EVIDENCE_EXTRA, [])
    if candidate is not None and candidate not in additional:
        st.session_state[_EVIDENCE_EXTRA] = [*additional, candidate]


def render_expansion(
    dataset: Dataset,
    pair: tuple[str, str],
    tropes: list[str],
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    analysis: StoreAnalysis | None = None,
) -> tuple[str, ...]:
    st.subheader("연관 트로프 확장 탐색")
    additional = st.multiselect(
        "조합에 추가할 트로프",
        [trope for trope in tropes if trope not in pair],
        format_func=dataset.trope_display_label,
        key=_EVIDENCE_EXTRA,
        disabled=len(tropes) == len(pair),
    )
    selected = (*pair, *additional)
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
    st.text("현재 조합  " + " + ".join(map(dataset.trope_display_label, selected)))
    st.caption(f"확장 조합 일치 캐릭터 {result.matching_count:,}명")
    if not result.candidates:
        st.info("현재 조합과 필터에 해당하는 추가 후보가 없습니다.")
        return selected

    top = result.candidates[:_EXPANSION_LIMIT]
    st.caption(f"후보 {len(result.candidates):,}개 중 {len(top):,}개 표시")
    st.dataframe(
        [
            {
                "트로프": dataset.trope_display_label(candidate.trope),
                "Count": candidate.count,
                "Support": candidate.support,
                "Confidence": candidate.confidence,
                "Lift": candidate.lift,
            }
            for candidate in top
        ],
        hide_index=True,
        column_config={
            "Support": st.column_config.NumberColumn(format="percent"),
            "Confidence": st.column_config.NumberColumn(format="percent"),
            "Lift": st.column_config.NumberColumn(format="%.3f"),
        },
    )
    candidate = st.selectbox(
        "추가할 후보",
        [dataset.stable_trope_id(item.trope) for item in top],
        format_func=dataset.trope_display_label,
        index=None,
        key=_EXPANSION_CANDIDATE,
    )
    st.button("후보 추가", disabled=candidate is None, on_click=_add_candidate)
    return selected


def render_evidence(
    dataset: Dataset,
    selected: tuple[str, ...],
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
) -> None:
    st.subheader("근거 캐릭터")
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
        [_character_row(character) for character in page.items], hide_index=True
    )
    choices = {
        character.char_id: _character_label(character) for character in page.items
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


def render_explorer(
    dataset: Dataset, metadata: MetadataRepository | None = None
) -> None:
    st.header("Explorer")
    if not dataset.characters:
        st.info("검색할 데이터가 없습니다.")
        return

    label = st.radio(
        "검색 대상",
        ("캐릭터", "작품", "트로프"),
        horizontal=True,
        key=_KIND,
        on_change=_clear,
        args=(_RESULT_PAGE, _SELECTION, _DETAIL_PAGE),
    )
    query = st.text_input(
        "검색어",
        key=_QUERY,
        on_change=_clear,
        args=(_RESULT_PAGE, _SELECTION, _DETAIL_PAGE),
    )
    if not query.strip():
        st.caption("이름의 일부를 입력하세요.")
        return

    offset = _offset(_RESULT_PAGE)
    kind = "work" if label == "작품" else "trope"
    if metadata is not None:
        kind = "character" if label == "캐릭터" else kind
        _render_store_results(dataset, metadata, kind, query, offset)
        return
    if label == "캐릭터":
        characters = search_characters(dataset, query, offset=offset)
        total = characters.total
        rows = [_character_row(character) for character in characters.items]
        choices = {
            character.char_id: _character_label(character)
            for character in characters.items
        }
    elif kind == "trope":
        tropes = search_tropes(dataset, query, offset=offset)
        total = tropes.total
        rows = [
            {label: group.name, "캐릭터 수": group.character_count}
            for _, group in tropes.items
        ]
        choices = {trope_id: group.name for trope_id, group in tropes.items}
    else:
        groups = search_groups(dataset, kind, query, offset=offset)
        total = groups.total
        rows = [
            {label: group.name, "캐릭터 수": group.character_count}
            for group in groups.items
        ]
        choices = {group.name: group.name for group in groups.items}

    st.caption(f"전체 일치 {total:,}개")
    if not total:
        st.info("검색 결과가 없습니다.")
        return
    _page_input("검색 결과 페이지", total, _RESULT_PAGE, _SELECTION, _DETAIL_PAGE)
    st.dataframe(rows, hide_index=True)
    selected = st.selectbox(
        "상세 보기",
        choices,
        index=None,
        format_func=choices.__getitem__,
        key=_SELECTION,
        on_change=_clear,
        args=(_DETAIL_PAGE,),
    )
    if selected is None:
        return

    if label == "캐릭터":
        _render_character_detail(dataset, selected, _DETAIL_PAGE, "상세 목록 페이지")
        return

    group_detail = get_group_detail(
        dataset, kind, selected, offset=_offset(_DETAIL_PAGE)
    )
    if group_detail is None:
        return
    related = group_detail.characters
    related_rows = [_character_row(character) for character in related.items]
    st.caption(f"{choices[selected]} · 관련 캐릭터 {related.total:,}개")
    _page_input("상세 목록 페이지", related.total, _DETAIL_PAGE)
    if related_rows:
        st.dataframe(related_rows, hide_index=True)


def _render_store_results(
    dataset: Dataset, metadata: MetadataRepository, kind: str, query: str, offset: int
) -> None:
    from trope_atlas.ui.resources import SEARCH_COLUMNS, SEARCH_EMPTY, SEARCH_PAGE

    try:
        results = metadata.search_page(kind, query, offset=offset, limit=PAGE_SIZE)
    except DataLoadError as error:
        st.error(str(error))
        return
    _page_input(SEARCH_PAGE, results.total, _RESULT_PAGE, _SELECTION, _DETAIL_PAGE)
    if not results.items:
        st.info(SEARCH_EMPTY)
        return
    page = results.items
    st.dataframe(
        [
            dict(
                zip(
                    SEARCH_COLUMNS,
                    (item.original, item.matched_label, item.source_id, item.entity_id),
                    strict=True,
                )
            )
            for item in page
        ],
        hide_index=True,
    )
    choices = {item.entity_id: f"{item.original} [{item.entity_id}]" for item in page}
    selected = st.selectbox(
        "상세 보기",
        choices,
        index=None,
        format_func=choices.__getitem__,
        key=_SELECTION,
        on_change=_clear,
        args=(_DETAIL_PAGE,),
    )
    if selected is None:
        return
    if kind == "character":
        _render_character_detail(dataset, selected, _DETAIL_PAGE, "상세 목록 페이지")
        return
    if kind == "work":
        key = next(
            (key for key in dataset.work_titles if key.work_id == selected), None
        )
        ids = dataset.work_key_to_characters.get(key, ())
    else:
        ids = dataset.trope_id_to_characters.get(selected, ())
    _page_input("상세 목록 페이지", len(ids), _DETAIL_PAGE)
    start = _offset(_DETAIL_PAGE)
    st.dataframe(
        [
            _character_row(dataset.characters[key])
            for key in sorted(ids)[start : start + PAGE_SIZE]
        ],
        hide_index=True,
    )
