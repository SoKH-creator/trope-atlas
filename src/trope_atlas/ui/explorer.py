import streamlit as st

from trope_atlas.data import Character, Dataset
from trope_atlas.data.search import (
    PAGE_SIZE,
    get_character_detail,
    get_group_detail,
    search_characters,
    search_groups,
)

_KIND = "explorer_kind"
_QUERY = "explorer_query"
_RESULT_PAGE = "explorer_result_page"
_SELECTION = "explorer_selection"
_DETAIL_PAGE = "explorer_detail_page"


def _clear(*keys: str) -> None:
    for key in keys:
        st.session_state.pop(key, None)


def reset_explorer() -> None:
    _clear(_KIND, _QUERY, _RESULT_PAGE, _SELECTION, _DETAIL_PAGE)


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
            character.char_id: f"{character.char_name} · {character.work} [{character.char_id}]"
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

    offset = _offset(_DETAIL_PAGE)
    if label == "캐릭터":
        detail = get_character_detail(dataset, selected, offset=offset)
        if detail is None:
            return
        st.dataframe([_character_row(detail.character)], hide_index=True)
        relation_label = "보유 트로프"
        related = detail.tropes
        related_rows = [{"트로프": name} for name in detail.tropes.items]
    else:
        group_detail = get_group_detail(dataset, kind, selected, offset=offset)
        if group_detail is None:
            return
        relation_label = "관련 캐릭터"
        related = group_detail.characters
        related_rows = [
            _character_row(character) for character in group_detail.characters.items
        ]
    st.caption(f"{choices[selected]} · {relation_label} {related.total:,}개")
    _page_input("상세 목록 페이지", related.total, _DETAIL_PAGE)
    if related_rows:
        st.dataframe(related_rows, hide_index=True)
