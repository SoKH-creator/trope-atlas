"""Sorting and stable selection shared by paginated results."""

from collections.abc import Callable, Hashable, Sequence
from unicodedata import normalize

import streamlit as st

from trope_atlas.ui.pagination import render_page_numbers

type Sort = tuple[str, bool]
type Column[T] = tuple[str, Callable[[T], str | int | float | None], bool]


def sort_rows[T](rows: Sequence[T], value, identity, descending: bool) -> list[T]:
    ordered = sorted(rows, key=identity)
    known = [row for row in ordered if value(row) is not None]
    unknown = [row for row in ordered if value(row) is None]
    return sorted(known, key=value, reverse=descending) + unknown


def ordered_rows[T](rows, columns: Sequence[Column[T]], identity, sort: Sort | None):
    if sort is None:
        return rows
    column, descending = sort
    value = next(getter for title, getter, _ in columns if title == column)
    return sort_rows(rows, value, identity, descending)


def _set_sort(sorts, pages, name, label, descending) -> None:
    current = sorts.get(name)
    sorts[name] = (
        label,
        not current[1] if current and current[0] == label else descending,
    )
    pages[name] = 1


def render_sort_headers(columns, sorts, pages, name, widths=None, *, help_text=None):
    active = sorts.get(name)
    with st.container(key=f"ta_sort_headers_{name}"):
        cells = st.columns(widths or len(columns), gap="small")
        for cell, (label, _, descending) in zip(cells, columns, strict=True):
            arrow = (
                ("▼" if active[1] else "▲") if active and active[0] == label else "↕"
            )
            cell.button(
                f"{label} {arrow}",
                key=f"dg_sort_{name}_{label}",
                width="stretch",
                help=help_text.get(label) if help_text else None,
                on_click=_set_sort,
                args=(sorts, pages, name, label, descending),
            )


def page_slice[T](rows: Sequence[T], pages, name: str, size: int):
    count = max(1, (len(rows) + size - 1) // size)
    current = pages[name] = min(max(1, pages.get(name, 1)), count)
    start = (current - 1) * size
    return rows[start : start + size], current, count


def toggle_selection(state, name: str, identity: Hashable) -> None:
    if state.get(name) == identity:
        state.pop(name, None)
    else:
        state[name] = identity


def retain_selection(state, name: str, valid):
    selected = state.get(name)
    if selected not in valid:
        state.pop(name, None)
        return None
    return selected


def render_selectable_results(
    rows,
    columns,
    identity,
    values,
    *,
    name,
    size,
    sorts,
    pages,
    selections,
    widths=None,
    search_text=None,
    max_height=None,
):
    selected = retain_selection(selections, name, {identity(row) for row in rows})
    if search_text is not None:
        search = st.text_input(
            "목록 검색",
            key=f"dg_list_search_{name}",
            on_change=pages.__setitem__,
            args=(name, 1),
        )
        query = normalize("NFKC", search).casefold().strip()
        if query:
            rows = [
                row
                for row in rows
                if query in normalize("NFKC", search_text(row)).casefold()
            ]
        if not rows:
            st.caption("검색 조건에 맞는 항목이 없습니다.")
    if not rows:
        return selected
    ordered = ordered_rows(rows, columns, identity, sorts.get(name))
    page, current, count = page_slice(ordered, pages, name, size)
    render_page_numbers(pages, name, current, count, "top")
    render_sort_headers(columns, sorts, pages, name, widths)
    with st.container(
        key=f"ta_result_body_{name}", height=max_height or "content", border=False
    ):
        for row in page:
            key = identity(row)
            active = key == selected
            with st.container(key=f"ta_result_row_{name}_{key}", border=active):
                cells = st.columns(
                    widths or len(columns), gap="small", vertical_alignment="center"
                )
                first, *rest = values(row)
                cells[0].button(
                    f"{'☑' if active else '☐'} {first}",
                    key=f"dg_row_{name}_{key}",
                    width="stretch",
                    type="primary" if active else "secondary",
                    on_click=toggle_selection,
                    args=(selections, name, key),
                )
                for cell, value in zip(cells[1:], rest, strict=True):
                    cell.text(str(value))
    render_page_numbers(pages, name, current, count, "bottom")
    return selected
