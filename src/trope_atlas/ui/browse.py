"""Portal search, bounded browse views and linked entity details."""

from contextlib import contextmanager
from dataclasses import replace

import streamlit as st

from trope_atlas.analysis import AnalysisFilters, analyze_expansion
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Dataset
from trope_atlas.data.demo import (
    DEMO_SOURCE,
    DEMO_SOURCES,
    DEMO_V2_CREDIT,
    DEMO_V2_SOURCE,
)
from trope_atlas.data.metadata import MetadataRepository
from trope_atlas.data.text import search_key
from trope_atlas.ui.catalog import Entry, Kind, search_catalog
from trope_atlas.ui.explorer import validate_panel
from trope_atlas.ui.pagination import render_page_numbers
from trope_atlas.ui.resources import KIND_LABELS, MEDIA, SEARCH_EMPTY
from trope_atlas.ui.result_table import ordered_rows, page_slice, render_sort_headers
from trope_atlas.ui.workspace import Conditions, Workspace

_PAGE_SIZE = 12


def _search_submit(state: Workspace, route: str, suggestion: str | None = None) -> None:
    state.query = st.session_state["dg_search"] if suggestion is None else suggestion
    if suggestion is not None:
        st.session_state["dg_search"] = suggestion
    tab = (
        state.tabs.get("kind", 0)
        if st.session_state.get("dg_route") == "통합 검색"
        else 0
    )
    state.tabs.clear()
    state.tabs["kind"] = tab
    st.session_state.pop("dg_kind", None)
    st.session_state["dg_route"] = route


def search_form(
    state: Workspace, catalog, route: str = "통합 검색", *, kinds=None, metadata=None
) -> None:
    with st.form("dg_search_form", border=False):
        field, submit = st.columns((5, 1), vertical_alignment="bottom")
        field.text_input(
            "검색어",
            value=state.query,
            key="dg_search",
            placeholder="검색어를 입력하세요",
            label_visibility="collapsed",
        )
        submit.form_submit_button(
            "검색",
            type="primary",
            on_click=_search_submit,
            args=(state, route),
            width="stretch",
        )

    suggestions = search_suggestions(catalog, state, kinds=kinds, metadata=metadata)
    if suggestions:
        st.caption("추천 검색어")
    for entry in suggestions:
        label = f"{KIND_LABELS[entry.kind]} · {_result_label(entry, catalog)}"
        original = search_key(entry.original)
        same_name = (
            sum(
                search_key(candidate.original) == original
                for candidate in catalog[entry.kind].values()
            )
            > 1
        )
        needle = search_key(state.query)
        canonical_match = any(
            needle in search_key(name) for name in (entry.original, entry.korean)
        )
        query = (
            state.query
            if not canonical_match
            else entry.original
            if same_name
            else entry.korean or entry.original
        )
        st.button(
            label,
            key=f"dg_suggest_{entry.kind}_{entry.key}",
            on_click=_search_submit,
            args=(state, route, query),
        )


def search_suggestions(catalog, state, *, kinds=None, metadata=None):
    if not state.query.strip():
        return []
    candidates = []
    for kind in kinds or catalog:
        rows, reviewed = _matches(kind, catalog, state, metadata)
        candidates.extend(
            replace(entry, aliases=(*entry.aliases, reviewed[entry.key].matched_label))
            if entry.key in reviewed
            else entry
            for entry in rows
        )
    return search_catalog(candidates, state.query, sort=state.sort)[:8]


def open_detail(state: Workspace, entry: Entry) -> None:
    if state.history and state.history[-1][1] == (entry.kind, entry.key):
        return
    state.history.append((st.session_state["dg_route"], (entry.kind, entry.key)))
    st.session_state["dg_route"] = "상세"


def _back(state: Workspace) -> None:
    route, _ = state.history.pop()
    st.session_state["dg_route"] = route


@contextmanager
def _page(rows, name: str, state: Workspace):
    rows, current, pages = page_slice(rows, state.tabs, name, _PAGE_SIZE)
    render_page_numbers(state.tabs, name, current, pages, "top")
    yield rows
    render_page_numbers(state.tabs, name, current, pages, "bottom")


def _description(entry: Entry, catalog, population: int) -> str:
    medium = MEDIA.get(entry.medium, "")
    if entry.kind == "character":
        work = catalog["work"][entry.work]
        year = f" · {_v2_year(work)}" if entry.source == DEMO_V2_SOURCE else ""
        return f"{catalog['work'][entry.work].label} · {medium}{year} · 트로프 {entry.tropes}개"
    if entry.kind == "work":
        year = (
            f"가상 공개 {entry.year}년"
            if entry.year is not None
            else "공개 연도 미확인"
        )
        if entry.source == DEMO_V2_SOURCE:
            year = _v2_year(entry)
        return (
            f"{medium} · {year} · 캐릭터 {entry.characters}명 · 트로프 {entry.tropes}개"
        )
    return (
        f"캐릭터 {entry.characters}명 · 작품 {entry.works}개 · "
        f"등장 비율 {entry.characters / population:.1%} (전체 {population}명 기준)"
        if population
        else "등장 비율 미확인"
    )


def _v2_year(work: Entry) -> str:
    return (
        f"가상 공개 연도 {work.year}년" if work.year is not None else "연도 정보 미확인"
    )


def _toggle(state: Workspace, key: str) -> None:
    if key in state.selected:
        state.selected = tuple(item for item in state.selected if item != key)
    else:
        state.selected = (*state.selected, key)


def _link(
    state: Workspace,
    entry: Entry,
    scope: str,
    label: str | None = None,
    *,
    detail: bool = False,
) -> None:
    line = st.columns((4, 1)) if entry.kind == "trope" else (st.container(),)
    if label is None and entry.kind == "work":
        label = f"{entry.label} · {MEDIA[entry.medium]}"
        if entry.source != DEMO_SOURCE:
            label = f"{label} · {entry.source}"
    with line[0]:
        opened = st.button(
            label or entry.label,
            key=f"dg_open_{scope}_{entry.key}",
            on_click=open_detail,
            args=(state, entry),
        )
        if detail and opened:
            st.rerun()
    if entry.kind == "trope":
        if entry.definition:
            line[0].caption(entry.definition)
        with line[1]:
            st.button(
                "− 제거" if entry.key in state.selected else "+ 선택",
                key=f"dg_add_{scope}_{entry.key}",
                on_click=_toggle,
                args=(state, entry.key),
            )


def _filter_changed(state: Workspace) -> None:
    tab = state.tabs.get("kind", 0)
    state.tabs.clear()
    state.tabs["kind"] = tab
    state.medium = st.session_state["dg_browse_medium"]
    state.sort = st.session_state["dg_browse_sort"]


def _matches(kind, catalog, state, metadata):
    entries = catalog[kind]
    reviewed = {}
    if metadata is not None and state.query.strip():
        by_id = (
            {key.work_id: key for key in entries}
            if kind == "work"
            else {key: key for key in entries}
        )
        reviewed = {
            by_id[match.entity_id]: match
            for match in metadata.name_matches(kind, state.query)
            if match.entity_id in by_id and match.label_id is not None
        }
    allowed_tropes = None
    if kind == "trope" and state.medium is not None:
        allowed_tropes = {
            key for key, entry in entries.items() if state.medium in entry.media
        }
    candidates = (
        replace(entry, aliases=(*entry.aliases, reviewed[entry.key].matched_label))
        if entry.key in reviewed
        else entry
        for entry in entries.values()
        if allowed_tropes is None or entry.key in allowed_tropes
    )
    return (
        search_catalog(candidates, state.query, medium=state.medium, sort=state.sort),
        reviewed,
    )


def render_browse(
    dataset: Dataset,
    state: Workspace,
    catalog,
    kind: Kind | None = None,
    *,
    metadata: MetadataRepository | None = None,
) -> None:
    st.header("통합 검색" if kind is None else f"{KIND_LABELS[kind]} 탐색")
    search_kinds = (
        (kind,)
        if kind
        else (
            (tuple(KIND_LABELS)[state.tabs["kind"] - 1],)
            if state.tabs.get("kind")
            else None
        )
    )
    search_form(
        state,
        catalog,
        "통합 검색" if kind is None else f"{KIND_LABELS[kind]} 탐색",
        kinds=search_kinds,
        metadata=metadata,
    )
    if kind is None:
        kinds = ("전체", *KIND_LABELS.values())
        tab = (
            st.segmented_control(
                "검색 유형",
                kinds,
                default=kinds[state.tabs.get("kind", 0)],
                key="dg_kind",
                label_visibility="collapsed",
            )
            or "전체"
        )
        state.tabs["kind"] = kinds.index(tab)
    columns = st.columns(2)
    with columns[0]:
        media = tuple(MEDIA)
        st.selectbox(
            "매체",
            media,
            index=media.index(state.medium),
            format_func=MEDIA.__getitem__,
            key="dg_browse_medium",
            on_change=_filter_changed,
            args=(state,),
        )
    with columns[1]:
        st.selectbox(
            "정렬",
            ("관련도", "빈도"),
            index=int(state.sort == "빈도"),
            key="dg_browse_sort",
            on_change=_filter_changed,
            args=(state,),
        )
    if kind is None:
        if not state.query:
            st.info("캐릭터, 작품, 트로프 이름을 검색하세요.")
            return
        groups = {kind_: _matches(kind_, catalog, state, metadata) for kind_ in catalog}
        if tab == "전체":
            for candidate, (rows, reviewed) in groups.items():
                if not rows:
                    continue
                st.subheader(KIND_LABELS[candidate])
                st.caption(f"전체 일치 {len(rows):,}개")
                for entry in rows[:3]:
                    _inline_result(dataset, state, entry, catalog, "group", reviewed)
                st.button(
                    f"{KIND_LABELS[candidate]} 전체 보기",
                    key=f"dg_all_{candidate}",
                    on_click=_select_kind,
                    args=(state, candidate),
                )
        else:
            candidate = next(key for key, title in KIND_LABELS.items() if title == tab)
            rows, reviewed = groups[candidate]
            _results(
                dataset, state, catalog, candidate, rows, search=True, reviewed=reviewed
            )
        if not any(rows for rows, _ in groups.values()):
            st.info(SEARCH_EMPTY)
        return
    rows, reviewed = _matches(kind, catalog, state, metadata)
    _results(
        dataset,
        state,
        catalog,
        kind,
        rows,
        search=bool(state.query.strip()),
        reviewed=reviewed,
    )


def _select_kind(state: Workspace, kind: Kind) -> None:
    st.session_state["dg_kind"] = KIND_LABELS[kind]
    state.tabs["kind"] = list(KIND_LABELS).index(kind) + 1


def _inline_result(
    dataset, state, entry, catalog, scope, reviewed, *, card=False
) -> None:
    with st.container(
        border=True,
        key=f"ta_result_{scope}_{entry.key}"
        if card
        else f"ta_search_result_{scope}_{entry.key}",
    ):
        _link(state, entry, scope, entry.korean or _result_label(entry, catalog))
        lines = [entry.original] if entry.korean else []
        lines.append(_description(entry, catalog, len(catalog["character"])))
        if not card:
            st.write("  \n".join(lines))
            lines = []
            characters, tropes = _related(dataset, entry, catalog)
            if entry.kind == "character" and tropes:
                lines.append(
                    "트로프 미리보기 · "
                    + " · ".join(e.korean or e.original for e in tropes[:5])
                )
            elif characters:
                lines.append(
                    "캐릭터 미리보기 · "
                    + " · ".join(e.korean or e.original for e in characters[:3])
                )
        if lines:
            st.caption("  \n".join(lines))
        if entry.key in reviewed:
            match = reviewed[entry.key]
            st.caption(f"일치 명칭 · {match.matched_label} · 출처 {match.source_id}")


def _results(dataset, state, catalog, kind, rows, *, search, reviewed) -> None:
    st.caption(f"전체 일치 {len(rows):,}개")
    if not rows:
        st.info(SEARCH_EMPTY)
        return
    size = 10 if search else 20 if kind == "trope" else 12
    name = f"browse_{kind}"
    population = len(catalog["character"])
    columns = (
        ("트로프", lambda entry: entry.label.casefold(), False),
        ("캐릭터", lambda entry: entry.characters, True),
        ("작품", lambda entry: entry.works, True),
        (
            "등장 비율",
            lambda entry: entry.characters / population if population else None,
            True,
        ),
    )
    if not search and kind == "trope":
        rows = ordered_rows(
            rows, columns, lambda entry: entry.key, state.sorts.get(name)
        )
    page, current, pages = page_slice(rows, state.tabs, name, size)
    render_page_numbers(state.tabs, name, current, pages, "top")
    if search:
        for entry in page:
            _inline_result(dataset, state, entry, catalog, "results", reviewed)
    elif kind == "trope":
        with st.container(key="ta_trope_table", border=True):
            render_sort_headers(columns, state.sorts, state.tabs, name, (4, 1, 1, 1))
            for entry in page:
                title, characters, works, support = st.columns(
                    (4, 1, 1, 1), vertical_alignment="center"
                )
                with title:
                    _link(state, entry, "results")
                characters.write(entry.characters)
                works.write(entry.works)
                support.write(
                    f"{entry.characters / population:.1%}" if population else "—"
                )
        st.caption(f"등장 비율 분모 · 전체 캐릭터 {population:,}명")
    else:
        with st.container(key="ta_browse_grid"):
            for entry in page:
                _inline_result(
                    dataset, state, entry, catalog, "results", reviewed, card=True
                )
    render_page_numbers(state.tabs, name, current, pages, "bottom")


def _result_label(entry: Entry, catalog) -> str:
    if entry.kind == "character":
        work = catalog["work"][entry.work]
        text = f"{entry.label} · {work.label} · {MEDIA[entry.medium]}"
    elif entry.kind == "work":
        text = f"{entry.label} · {MEDIA[entry.medium]}"
    else:
        text = entry.label
    return f"{text} · {entry.source}" if entry.source not in DEMO_SOURCES else text


def _related(dataset: Dataset, entry: Entry, catalog):
    if entry.kind == "character":
        ids = dataset.work_key_to_characters[entry.work] - {
            dataset.resolve_character_id(entry.key)
        }
        trope_ids = dataset.analysis_trope_keys(dataset.resolve_character_id(entry.key))
    elif entry.kind == "work":
        ids = dataset.work_key_to_characters[entry.key]
        trope_ids = set().union(*(dataset.analysis_trope_keys(id_) for id_ in ids))
    else:
        ids = dataset.trope_id_to_characters[entry.key]
        trope_ids = set()
    characters = [
        catalog["character"][dataset.characters[id_].internal_id] for id_ in ids
    ]
    tropes = [catalog["trope"][dataset.stable_trope_id(key)] for key in trope_ids]
    return search_catalog(characters, ""), search_catalog(tropes, "")


def _prepare(state: Workspace, entry: Entry) -> None:
    work = (entry.key,) if entry.kind == "work" else None
    options = (
        tuple(dict.fromkeys((entry.key, *state.selected)))
        if entry.kind == "trope"
        else state.selected
    )
    state.transfer = Conditions(AnalysisFilters(work_keys=work), options)


def render_detail(
    dataset: Dataset,
    state: Workspace,
    catalog,
    analysis: StoreAnalysis | None = None,
) -> None:
    if not state.history:
        st.info("검색 또는 탐색에서 상세 항목을 선택하세요.")
        return
    _, (kind, key) = state.history[-1]
    entry = catalog[kind][key]
    st.button("뒤로", on_click=_back, args=(state,))
    with st.container(border=True, key="ta_detail_summary"):
        st.caption(f"데이터 탐색 / {KIND_LABELS[kind]}")
        st.header(entry.korean or entry.original)
        if entry.korean:
            st.caption(entry.original)
        st.caption(_description(entry, catalog, len(dataset.characters)))
    _render_detail_tabs(dataset, state, catalog, entry, analysis)


def _cooccurring(dataset, state, key, analysis):
    context = (state.fingerprint, key)
    previous = st.session_state.get("dg_detail_cooccurring")
    if previous is None or previous[0] is not dataset or previous[1] != context:
        result = (
            analysis.expansion((key,), sort_by="count")
            if analysis
            else analyze_expansion(dataset, (key,), sort_by="count")
        )
        previous = (dataset, context, result)
        st.session_state["dg_detail_cooccurring"] = previous
    return previous[2]


@st.fragment
def _render_detail_tabs(dataset, state, catalog, entry, analysis):
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    kind, key = entry.kind, entry.key
    characters, tropes = _related(dataset, entry, catalog)
    overview, related, combination = st.tabs(
        ("개요", "관련 데이터", "조합 탐색"),
        key=f"dg_detail_tabs_{kind}_{key}",
        on_change="rerun",
    )
    with overview:
        if kind == "trope":
            st.write(entry.definition or "정의 미확인")
            with st.expander("연관 트로프"):
                if st.checkbox("동시 등장 트로프 보기", key=f"dg_cooccurring_{key}"):
                    result = _cooccurring(dataset, state, key, analysis)
                    if not result.candidates:
                        st.info("동시 등장한 트로프가 없습니다.")
                    for candidate in result.candidates[:_PAGE_SIZE]:
                        other = catalog["trope"][
                            dataset.stable_trope_id(candidate.trope)
                        ]
                        _link(state, other, "cooccurring", detail=True)
                        st.caption(
                            f"동시 등장 {candidate.count:,}명 · 전체 {result.character_count:,}명 기준"
                        )
        else:
            if kind == "work":
                with st.container(key="ta_detail_two_work"):
                    ranked_column, members_column = st.columns(2)
                    with ranked_column:
                        st.subheader("기록된 트로프가 많은 캐릭터")
                        for character in search_catalog(characters, "", sort="빈도")[
                            :3
                        ]:
                            _link(state, character, "work_main", detail=True)
                    with members_column:
                        st.subheader(f"작품 캐릭터 · {len(characters):,}명")
                        _character_links(
                            state, characters, catalog, key, "overview_chars"
                        )
            st.subheader("기록된 트로프")
            if kind == "work":
                members = dataset.work_key_to_characters[key]
                ranked = sorted(
                    tropes,
                    key=lambda trope: (
                        -len(dataset.trope_id_to_characters[trope.key] & members),
                        trope.label,
                    ),
                )
                with _page(ranked, f"overview_{key}", state) as page:
                    for trope in page:
                        _link(state, trope, "overview", detail=True)
                        count = len(dataset.trope_id_to_characters[trope.key] & members)
                        st.caption(
                            f"작품 내 {count:,}/{len(members):,}명 ({count / len(members):.1%}) · "
                            f"전체 {trope.characters:,}/{len(dataset.characters):,}명"
                        )
            else:
                _render_trope_links(state, tropes, f"overview_{key}", "overview")
        with st.expander("출처 및 근거"):
            st.write(
                "소금유리 연대기 가상 설정"
                if entry.source == DEMO_SOURCE
                else DEMO_V2_CREDIT
                if entry.source == DEMO_V2_SOURCE
                else entry.source
            )
            st.write(f"원문 · {entry.original}")
            raw = (
                dataset.characters[dataset.resolve_character_id(key)]
                if kind == "character"
                else None
            )
            st.code(raw.source_char_id or raw.char_id if raw else entry.original)
    with related:
        if kind == "character":
            work = catalog["work"][entry.work]
            with st.container(key="ta_detail_two_character"):
                work_column, people_column = st.columns(2)
                with work_column, st.container(border=True, key="ta_detail_work_card"):
                    st.subheader("소속 작품")
                    st.write(work.korean or work.original)
                    if work.korean:
                        st.caption(work.original)
                    st.caption(_description(work, catalog, len(dataset.characters)))
                    _link(state, work, "character_work", "작품 상세 보기", detail=True)
                with people_column:
                    st.subheader("같은 작품의 캐릭터")
                    _character_links(state, characters, catalog, key, "related_chars")
        elif kind == "trope":
            with st.container(key="ta_detail_two_related"):
                works_column, characters_column = st.columns(2)
                with works_column:
                    st.subheader("등장 작품")
                    works = search_catalog(
                        {
                            char.work: catalog["work"][char.work] for char in characters
                        }.values(),
                        "",
                    )
                    with _page(works, f"works_{key}", state) as page:
                        for work in page:
                            _link(state, work, "related_works", detail=True)
                with characters_column:
                    st.subheader("등장 캐릭터")
                    _character_links(state, characters, catalog, key, "related_chars")
        else:
            st.subheader("작품 트로프")
            _render_trope_links(state, tropes, f"work_tropes_{key}", "related_tropes")
            st.subheader(f"작품 캐릭터 · {len(characters):,}명")
            _character_links(state, characters, catalog, key, "related_chars")
    with combination:
        _render_detail_combination(state, entry, catalog, tropes, combination.open)
    validate_panel(validate)


def _render_trope_links(state, tropes, name, link_scope):
    with _page(tropes, name, state) as page:
        with st.container(height=280 if len(page) > 6 else "content", border=False):
            for trope in page:
                _link(state, trope, link_scope, detail=True)


def _render_detail_combination(state, entry, catalog, tropes, active):
    base = (entry.key,) if entry.kind == "trope" else ()
    options = tuple(dict.fromkeys((*base, *state.selected)))
    with st.container(key="ta_detail_combination"):
        selection, choices = st.columns((1, 2))
        with selection, st.container(border=True, key="ta_detail_selection"):
            st.subheader(f"선택한 트로프 {len(options)}개")
            st.caption("현재 편집 조합 · 분석에 적용하려면 조건 전달을 확인하세요.")
            if entry.kind == "work":
                st.caption(f"전달 범위 · {entry.label} · {MEDIA[entry.medium]}")
            if not options:
                st.write("선택한 트로프가 없습니다.")
            for key in options:
                trope = catalog["trope"][key]
                st.write(trope.label)
                if key in base:
                    st.caption("기준 트로프")
                else:
                    st.button(
                        "제거",
                        key=f"dg_detail_remove_{entry.kind}_{entry.key}_{key}",
                        help=f"{trope.label} 제거",
                        on_click=_toggle,
                        args=(state, key),
                    )
            if st.button(
                "연관성 분석으로 보내기", on_click=_prepare, args=(state, entry)
            ):
                st.rerun()
        if base and not active:
            return
        with choices, st.expander("조합 준비", expanded=True):
            st.caption("이름으로 상세를 열고, 선택 버튼으로 조합을 편집하세요.")
            if base:
                tropes = search_catalog(
                    [
                        trope
                        for key, trope in catalog["trope"].items()
                        if key != entry.key
                    ],
                    "",
                )
            with _page(tropes, f"combo_{entry.key}", state) as page:
                for trope in page:
                    _link(state, trope, "combo", detail=True)


def _character_links(state, characters, catalog, key, name) -> None:
    if not characters:
        st.info("표시할 캐릭터가 없습니다.")
        return
    page_name = "chars" if name == "related_chars" else name
    with _page(characters, f"{page_name}_{key}", state) as page:
        for character in page:
            _link(
                state, character, name, _result_label(character, catalog), detail=True
            )
