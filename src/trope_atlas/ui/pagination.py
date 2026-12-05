"""Shared numbered page controls."""

import streamlit as st


def render_page_numbers(
    page_state: dict[str, int], name, current, pages, position
) -> None:
    if pages < 2:
        return
    first = max(1, min(current - 2, pages - 4))
    numbers = range(first, min(first + 5, pages + 1))
    controls = [("‹", current - 1), *((str(n), n) for n in numbers), ("›", current + 1)]
    with st.container(key=f"ta_pages_{name}_{position}", width="content"):
        for column, (title, target) in zip(
            st.columns(len(controls)), controls, strict=True
        ):
            column.button(
                title,
                key=f"dg_page_{name}_{position}_{title}",
                type="primary" if target == current else "secondary",
                disabled=target < 1 or target > pages,
                on_click=page_state.__setitem__,
                args=(name, target),
                help="이전 페이지"
                if title == "‹"
                else "다음 페이지"
                if title == "›"
                else f"{title}페이지",
            )
