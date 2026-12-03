import streamlit as st

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.data import Character, Dataset
from trope_atlas.data.search import (
    PAGE_SIZE,
    get_character_detail,
    get_evidence_characters,
    get_group_detail,
    search_characters,
    search_groups,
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


def _clear(*keys: str) -> None:
    for key in keys:
        st.session_state.pop(key, None)


def reset_explorer() -> None:
    _clear(_KIND, _QUERY, _RESULT_PAGE, _SELECTION, _DETAIL_PAGE)


def reset_evidence() -> None:
    _clear(
        _EVIDENCE_OPEN,
        _EVIDENCE_EXTRA,
        _EVIDENCE_CONTEXT,
        _EVIDENCE_PAGE,
        _EVIDENCE_SELECTION,
        _EVIDENCE_DETAIL_PAGE,
    )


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


def render_evidence(
    dataset: Dataset,
    pair: tuple[str, str],
    tropes: list[str],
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

    extras = [trope for trope in tropes if trope not in pair]
    previous = st.session_state.get(_EVIDENCE_EXTRA, [])
    retained = [trope for trope in previous if trope not in pair]
    if retained != previous:
        st.session_state[_EVIDENCE_EXTRA] = retained
    additional = st.multiselect(
        "근거 조회에 추가할 트로프", extras, key=_EVIDENCE_EXTRA, disabled=not extras
    )
    selected = (*pair, *additional)
    context = (frozenset(selected), filters.medium, frozenset(filters.works))
    if st.session_state.get(_EVIDENCE_CONTEXT) != context:
        _clear(_EVIDENCE_PAGE, _EVIDENCE_SELECTION, _EVIDENCE_DETAIL_PAGE)
        st.session_state[_EVIDENCE_CONTEXT] = context

    st.caption(
        "위 통계는 A·B 기준입니다. 근거 목록은 A·B와 추가 트로프를 모두 만족해야 합니다."
    )
    page = get_evidence_characters(
        dataset, selected, scope=scope, offset=_offset(_EVIDENCE_PAGE)
    )
    st.caption(f"근거 캐릭터 전체 일치 {page.total:,}명")
    if additional and not filters.meets_minimum(page.total):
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


def render_explorer(dataset: Dataset) -> None:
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
    if label == "캐릭터":
        characters = search_characters(dataset, query, offset=offset)
        total = characters.total
        rows = [_character_row(character) for character in characters.items]
        choices = {
            character.char_id: _character_label(character)
            for character in characters.items
        }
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
