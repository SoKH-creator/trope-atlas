"""Portal search, bounded browse views and linked entity details."""

from contextlib import contextmanager
from dataclasses import replace
from operator import attrgetter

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


def _search_submit(state: Workspace, route: str) -> None:
    state.query = st.session_state["dg_search"].strip()
    tab = (
        state.tabs.get("kind", 0)
        if st.session_state.get("dg_route") == "통합 검색"
        else 0
    )
    for key in tuple(state.tabs):
        if key.startswith("browse_"):
            state.tabs.pop(key)
    state.tabs["kind"] = tab
    st.session_state.pop("dg_kind", None)
    st.session_state["dg_route"] = route


def search_form(
    state: Workspace, catalog, route: str = "통합 검색", *, kinds=None, metadata=None
) -> None:
    with st.container(key="ta_search_box"):
        _search_box(state, catalog, route, kinds=kinds, metadata=metadata)


def _search_box(state, catalog, route, *, kinds, metadata):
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
        with st.container(key="ta_search_suggestions"):
            st.caption("제출한 검색어의 추천 항목")
            for entry in suggestions:
                label = f"{KIND_LABELS[entry.kind]} · {_result_label(entry, catalog)}"
                if st.button(
                    label, key=f"dg_suggest_{entry.kind}_{entry.key}", width="stretch"
                ):
                    open_detail(state, entry)
                    st.rerun()


def search_suggestions(catalog, state, *, kinds=None, metadata=None):
    if not state.query.strip():
        return []
    kinds = tuple(catalog) if kinds is None else tuple(kinds)
    matches = _browse_matches(kinds, catalog, state, metadata)
    if kinds in state.search_suggestions:
        return state.search_suggestions[kinds]
    candidates = []
    for kind in kinds:
        rows, reviewed = matches[kind]
        candidates.extend(
            replace(entry, aliases=(*entry.aliases, reviewed[entry.key].matched_label))
            if entry.key in reviewed
            else entry
            for entry in rows
        )
    suggestions = search_catalog(candidates, state.query, sort="빈도")[:8]
    state.search_suggestions[kinds] = suggestions
    return suggestions


def open_detail(state: Workspace, entry: Entry) -> None:
    route = st.session_state["dg_route"]
    if (
        route == "상세"
        and state.history
        and state.history[-1][1] == (entry.kind, entry.key)
    ):
        return
    state.history.append((route, (entry.kind, entry.key)))
    st.session_state["dg_route"] = "상세"


def _back(state: Workspace) -> None:
    from trope_atlas.ui.portal import navigate

    route, _ = state.history.pop()
    navigate(route)


@contextmanager
def _page(rows, name: str, state: Workspace, size: int = _PAGE_SIZE):
    rows, current, pages = page_slice(rows, state.tabs, name, size)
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
    show_definition: bool = True,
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
        if opened:
            st.rerun()
    if entry.kind == "trope":
        if show_definition and (entry.definition or detail):
            line[0].caption(entry.definition or "정의 미확인")
        with line[1]:
            st.button(
                "− 제거" if entry.key in state.selected else "+ 선택",
                key=f"dg_add_{scope}_{entry.key}",
                on_click=_toggle,
                args=(state, entry.key),
            )


def _filter_changed(state: Workspace) -> None:
    tab = state.tabs.get("kind", 0)
    for key in tuple(state.tabs):
        if key.startswith("browse_"):
            state.tabs.pop(key)
    state.tabs["kind"] = tab
    state.medium = st.session_state["dg_browse_medium"]
    state.sort = st.session_state["dg_browse_sort"]


def _browse_matches(kinds, catalog, state, metadata):
    context = (state.query, state.medium, state.sort)
    if state.search_context != context:
        state.search_context = context
        state.search_matches.clear()
        state.search_suggestions.clear()
    missing = tuple(kind for kind in kinds if kind not in state.search_matches)
    if missing:
        aliases = (
            metadata.reviewed_name_matches(missing, state.query)
            if metadata is not None and state.query.strip()
            else {}
        )
        for kind in missing:
            state.search_matches[kind] = _matches(
                kind, catalog, state, aliases.get(kind, ())
            )
    return {kind: state.search_matches[kind] for kind in kinds}


def _matches(kind, catalog, state, aliases):
    entries = catalog[kind]
    reviewed = {}
    if aliases:
        by_id = (
            {key.work_id: key for key in entries}
            if kind == "work"
            else {key: key for key in entries}
        )
        reviewed = {
            by_id[match.entity_id]: match
            for match in aliases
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


def render_browse(dataset, state, catalog, kind=None, *, metadata=None, validate=None):
    st.header("통합 검색" if kind is None else f"{KIND_LABELS[kind]} 탐색")
    _browse_panel(dataset, state, catalog, kind, metadata=metadata, validate=validate)


@st.fragment
def _browse_panel(
    dataset: Dataset,
    state: Workspace,
    catalog,
    kind: Kind | None = None,
    *,
    metadata: MetadataRepository | None = None,
    validate=None,
) -> None:
    if st.session_state.get("dg_route") == "상세":
        st.rerun()
    validate_panel(validate)
    is_candidates = kind is None and state.tabs.get("kind") == len(KIND_LABELS) + 1
    search_kinds = (
        (kind,)
        if kind
        else (
            (tuple(KIND_LABELS)[state.tabs["kind"] - 1],)
            if 0 < state.tabs.get("kind", 0) <= len(KIND_LABELS)
            else None
        )
    )
    search_form(
        state,
        catalog,
        "통합 검색" if kind is None else f"{KIND_LABELS[kind]} 탐색",
        kinds=() if is_candidates else search_kinds,
        metadata=metadata,
    )
    if kind is None:
        kinds = ("전체", *KIND_LABELS.values(), "유형 후보")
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
    if kind is None and tab == "유형 후보":
        _candidate_search(state, catalog, validate)
        validate_panel(validate)
        return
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
        active = (
            catalog
            if tab == "전체"
            else (next(key for key, label in KIND_LABELS.items() if label == tab),)
        )
        groups = _browse_matches(active, catalog, state, metadata)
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
        validate_panel(validate)
        return
    rows, reviewed = _browse_matches((kind,), catalog, state, metadata)[kind]
    _results(
        dataset,
        state,
        catalog,
        kind,
        rows,
        search=bool(state.query.strip()),
        reviewed=reviewed,
    )
    validate_panel(validate)


def _candidate_search(state, catalog, validate):
    from trope_atlas.ui.discovery import current_candidate_search
    from trope_atlas.ui.portal import DISCOVERY, follow_link

    cached = current_candidate_search(state)
    combos = (
        {tuple(sorted(row.tropes)): row for row in cached.result.candidates}
        if cached
        else {}
    )
    if state.selected:
        combos.setdefault(tuple(sorted(state.selected)), None)
    st.caption(
        "현재 계산 결과와 직접 선택한 조합을 검색합니다. 후보는 확정 유형이 아닙니다."
    )
    if not combos:
        if st.button("유형 발견에서 후보 탐색을 실행하세요", key="dg_find_candidates"):
            state.discovery_mode = "자동 유형 후보 탐색"
            follow_link(state, DISCOVERY)
            st.rerun()
        return

    needle = search_key(state.query)
    rows = []
    for keys, candidate in combos.items():
        entries = [catalog["trope"][key] for key in keys]
        label = " + ".join(entry.label for entry in entries)
        ranks = [entry.rank(needle) for entry in entries]
        rank = 0 if not needle or search_key(label) == needle else min(ranks)
        if rank == 3 and needle in search_key(label):
            rank = 2
        if rank < 3:
            rows.append(
                (rank, -(candidate.count if candidate else 0), keys, label, candidate)
            )
    rows.sort(key=lambda row: row[:3])
    st.caption(f"전체 일치 {len(rows):,}개")
    if not rows:
        st.info(SEARCH_EMPTY)
        return
    with _page(rows, "browse_candidates", state, 10) as page:
        for _, _, keys, label, candidate in page:
            suffix = f"{candidate.count:,}명" if candidate else "직접 선택한 조합"
            if st.button(
                f"{label} · {suffix}",
                key=f"dg_candidate_search_{keys}",
                width="stretch",
            ):
                validate_panel(validate)
                if candidate:
                    state.candidate_focus = candidate.tropes
                    state.discovery_mode = "자동 유형 후보 탐색"
                    follow_link(state, DISCOVERY)
                    st.rerun()
                state.transfer = Conditions(tropes=keys)
                state.transfer_tropes_only = True
                state.transfer_target = DISCOVERY
                st.rerun()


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


def _prepare(state: Workspace, entry: Entry, target: str) -> None:
    work = (entry.key,) if entry.kind == "work" else None
    options = (
        tuple(dict.fromkeys((entry.key, *state.selected)))
        if entry.kind == "trope"
        else state.selected
    )
    state.transfer = Conditions(AnalysisFilters(work_keys=work), options)
    state.transfer_target = target
    state.transfer_tropes_only = work is None


def render_detail(
    dataset: Dataset,
    state: Workspace,
    catalog,
    analysis: StoreAnalysis | None = None,
) -> None:
    if not state.history:
        st.info("검색 또는 탐색에서 상세 항목을 선택하세요.")
        return
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    from trope_atlas.ui.portal import available_route

    origin, (kind, key) = state.history[-1]
    entry = catalog[kind][key]
    st.button(
        f"← {available_route(origin)} / {KIND_LABELS[kind]} 상세",
        key="dg_detail_back",
        on_click=_back,
        args=(state,),
    )
    with st.container(border=True, key="ta_detail_summary"):
        st.caption(f"데이터 탐색 / {KIND_LABELS[kind]}")
        st.header(entry.korean or entry.original)
        if entry.korean:
            st.caption(entry.original)
        tab_key = f"dg_detail_tabs_{kind}_{key}"
        if kind == "trope":
            st.caption(_description(entry, catalog, len(dataset.characters)))
        else:
            st.caption(MEDIA[entry.medium])
            _detail_actions(dataset, state, entry, analysis, tab_key)
    validate_panel(validate)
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


_DETAIL_TABS = ("개요", "관련 데이터", "조합 탐색")


def _detail_actions(dataset, state, entry, analysis, tab_key):
    if entry.kind == "character":
        if st.button("캐릭터 지도에서 보기", key="dg_detail_map"):
            _open_map(dataset, state, entry)
        st.button(
            "조합 탐색",
            key="dg_detail_show_combo",
            on_click=st.session_state.__setitem__,
            args=(tab_key, _DETAIL_TABS[2]),
        )
        return

    from trope_atlas.analysis.eras import resolve_years
    from trope_atlas.ui.eras import ERAS
    from trope_atlas.ui.portal import DISCOVERY, available_route

    year = entry.year
    if entry.source in DEMO_SOURCES or analysis:
        verified = resolve_years(
            dataset,
            analysis.cache.store.metadata if analysis else None,
            work_keys=(entry.key,),
        ).get(entry.key)
        year = verified.year if verified else None
    if year is None:
        st.caption("작품 시작 연도 미확인")
    else:
        label = "가상 공개" if entry.source in DEMO_SOURCES else "작품 시작 연도"
        st.caption(f"{label} {year}년")
    members = dataset.work_key_to_characters[entry.key]
    with st.container(key="ta_detail_metrics"):
        for cell, (key, label, unit), value in zip(
            st.columns(3),
            (
                ("characters", "등장 캐릭터", "명"),
                ("tropes", "고유 트로프", "개"),
                ("records", "트로프 기록", "건"),
            ),
            (
                len(members),
                entry.tropes,
                sum(len(dataset.analysis_trope_keys(member)) for member in members),
            ),
            strict=True,
        ):
            with cell, st.container(key=f"ta_work_stat_{key}", border=True):
                st.metric(label, f"{value:,}{unit}")
    actions = st.columns(2)
    if actions[0].button("작품 범위에서 분석", key="dg_detail_work_analysis"):
        state.transfer = Conditions(
            AnalysisFilters(medium=entry.medium, work_keys=(entry.key,))
        )
        state.transfer_target = DISCOVERY
        state.transfer_scope_only = True
        state.transfer_work_only = True
    if available_route(ERAS) == ERAS and actions[1].button(
        "연대기에서 보기", key="dg_detail_timeline"
    ):
        if year is None:
            actions[1].info(
                "작품 시작 연도가 미확인이어서 연대기에서 선택할 수 없습니다."
            )
        else:
            state.transfer = Conditions(
                AnalysisFilters(medium=entry.medium, work_keys=(entry.key,))
            )
            state.transfer_target = ERAS
            state.transfer_scope_only = True
            state.transfer_work_only = True
            state.detail_transfer_focus = (entry.key, year)


def _open_map(dataset, state, entry):
    from trope_atlas.ui.character_map import MAP, _partition
    from trope_atlas.ui.portal import follow_link

    if (
        state.character_map
        and entry.key not in _partition(dataset, state.character_map)[1]
    ):
        state.transfer = Conditions()
        state.transfer_target = MAP
        state.detail_transfer_focus = entry.key
    else:
        state.detail_map_focus = entry.key
        follow_link(state, MAP)
        st.rerun()


def _show_related(state, entry, target):
    st.session_state[f"dg_detail_tabs_{entry.kind}_{entry.key}"] = _DETAIL_TABS[1]
    state.detail_related_focus[entry.key] = target


@st.fragment
def _render_detail_tabs(dataset, state, catalog, entry, analysis):
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    kind, key = entry.kind, entry.key
    tab_key = f"dg_detail_tabs_{kind}_{key}"
    if tab_key not in st.session_state and tab_key in state.detail_tabs:
        st.session_state[tab_key] = state.detail_tabs[tab_key]
    overview, related, combination = st.tabs(
        _DETAIL_TABS,
        key=tab_key,
        on_change="rerun",
    )
    state.detail_tabs[tab_key] = st.session_state[tab_key]
    if overview.open:
        with overview:
            if kind == "trope":
                _trope_overview(dataset, state, catalog, entry, analysis)
            else:
                characters, tropes = _related(dataset, entry, catalog)
                if kind == "character":
                    _character_overview(state, catalog, entry, tropes, validate)
                else:
                    _work_overview(dataset, state, entry, characters, tropes)
            _detail_sources(dataset, entry)
    if related.open:
        with related:
            characters, tropes = _related(dataset, entry, catalog)
            if kind == "character":
                _detail_list_fragment(
                    state,
                    entry,
                    characters,
                    "same_work",
                    "같은 작품의 다른 캐릭터",
                    validate,
                )
                _detail_similarity(dataset, state, catalog, entry, validate)
            elif kind == "work":
                counts = _work_trope_counts(dataset, key, tropes)
                with st.container(key="ta_detail_two_work_related"):
                    people, features = st.columns(2)
                    focus = state.detail_related_focus.get(key)
                    if focus:
                        st.caption(
                            f"전체 {focus} 목록 · 검색과 페이지 상태를 유지합니다."
                        )
                    with people:
                        _detail_list_fragment(
                            state,
                            entry,
                            characters,
                            "work_people",
                            "등장 캐릭터",
                            validate,
                            focus=focus == "캐릭터",
                        )
                    with features:
                        _detail_list_fragment(
                            state,
                            entry,
                            tropes,
                            "work_tropes",
                            "고유 트로프",
                            validate,
                            counts=counts,
                            population=len(characters),
                            focus=focus == "트로프",
                        )
            else:
                _trope_related(state, catalog, key, characters)
    if combination.open:
        with combination:
            _, tropes = _related(dataset, entry, catalog)
            _render_detail_combination(state, entry, catalog, tropes, validate)
    validate_panel(validate)


def _trope_overview(dataset, state, catalog, entry, analysis):
    key = entry.key
    st.write(entry.definition or "정의 미확인")
    with st.expander("연관 트로프"):
        if st.checkbox("동시 등장 트로프 보기", key=f"dg_cooccurring_{key}"):
            result = _cooccurring(dataset, state, key, analysis)
            if not result.candidates:
                st.info("동시 등장한 트로프가 없습니다.")
            for candidate in result.candidates[:_PAGE_SIZE]:
                other = catalog["trope"][dataset.stable_trope_id(candidate.trope)]
                _link(state, other, "cooccurring", detail=True)
                st.caption(
                    f"동시 등장 {candidate.count:,}명 · 전체 {result.character_count:,}명 기준"
                )


def _trope_related(state, catalog, key, characters):
    with st.container(key="ta_detail_two_related"):
        works_column, characters_column = st.columns(2)
        with works_column:
            st.subheader("등장 작품")
            works = search_catalog(
                {char.work: catalog["work"][char.work] for char in characters}.values(),
                "",
            )
            with _page(works, f"works_{key}", state) as page:
                for work in page:
                    _link(state, work, "related_works", detail=True)
        with characters_column:
            st.subheader("등장 캐릭터")
            _character_links(state, characters, catalog, key, "related_chars")


def _detail_sources(dataset, entry):
    with st.expander("출처 및 원본 식별 정보"):
        st.write(
            "소금유리 연대기 가상 설정"
            if entry.source == DEMO_SOURCE
            else DEMO_V2_CREDIT
            if entry.source == DEMO_V2_SOURCE
            else entry.source
        )
        st.write(f"원문 · {entry.original}")
        if entry.kind == "character":
            raw = dataset.characters[dataset.resolve_character_id(entry.key)]
            st.code(raw.source_char_id or raw.char_id)
        else:
            st.code(entry.key.work_id if entry.kind == "work" else entry.key)


def _character_overview(state, catalog, entry, tropes, validate):
    work = catalog["work"][entry.work]
    with st.container(key="ta_detail_two_character_overview"):
        membership, features = st.columns(2)
        with membership:
            with st.container(border=True, key="ta_detail_work_card"):
                st.subheader("소속 작품")
                st.write(work.korean or work.original)
                if work.korean:
                    st.caption(work.original)
                st.caption(MEDIA[work.medium])
                _link(state, work, "character_work", "작품 상세 보기", detail=True)
            st.markdown("#### 데이터 안내")
            st.caption(
                "트로프는 기록된 특성입니다. 기록되지 않은 특성도 있을 수 있습니다."
            )
        with features:
            _detail_list_fragment(
                state, entry, tropes, "overview", "기록된 트로프", validate
            )


def _work_trope_counts(dataset, key, tropes):
    members = dataset.work_key_to_characters[key]
    return {
        trope.key: len(dataset.trope_id_to_characters[trope.key] & members)
        for trope in tropes
    }


def _work_overview(dataset, state, entry, characters, tropes):
    counts = _work_trope_counts(dataset, entry.key, tropes)
    population = len(characters)
    with st.container(key="ta_detail_two_work"):
        people, features = st.columns(2)
        with people:
            st.subheader(f"등장 캐릭터 · {population:,}명")
            st.caption("기록된 트로프 수 순 · 서사상 비중과 별개입니다.")
            for character in sorted(
                characters, key=lambda item: (-item.tropes, item.key)
            )[:4]:
                _detail_row(
                    state,
                    character,
                    "work_top_people",
                    f"기록된 트로프 {character.tropes:,}개",
                )
            st.button(
                "전체 캐릭터 보기",
                on_click=_show_related,
                args=(state, entry, "캐릭터"),
            )
        with features:
            st.subheader("주요 트로프")
            st.caption(f"작품 내 등장 캐릭터 비율 · N={population:,}")
            for trope in sorted(tropes, key=lambda item: (-counts[item.key], item.key))[
                :5
            ]:
                count = counts[trope.key]
                _detail_row(
                    state,
                    trope,
                    "work_top_tropes",
                    _work_ratio(count, population),
                    progress=count / population if population else None,
                )
            if not population:
                st.caption("작품 내 비율 미정")
            st.button(
                "전체 트로프 보기",
                on_click=_show_related,
                args=(state, entry, "트로프"),
            )


def _work_ratio(count, population):
    return (
        f"작품 내 {count:,}/{population:,}명 · {count / population:.1%}"
        if population
        else "작품 내 비율 미정"
    )


def _detail_row(state, item, name, caption="", *, show_definition=False, progress=None):
    with st.container(key=f"ta_detail_row_{name}_{item.key}"):
        _link(
            state,
            item,
            name,
            item.korean or item.original,
            show_definition=False,
        )
        if item.korean:
            st.caption(item.original)
        if show_definition:
            st.caption(item.definition or "정의 미확인")
        if caption:
            st.caption(caption)
        if progress is not None:
            st.progress(progress)


def _detail_list(
    state,
    entry,
    rows,
    scope,
    title,
    validate,
    *,
    counts=None,
    population=0,
    focus=False,
):
    validate_panel(validate)
    name = f"{scope}_{entry.key}"
    people = scope in ("same_work", "work_people")
    unit = "명" if people else "개"
    st.subheader(f"{title} · {len(rows):,}{unit}", anchor=False)
    if focus:
        st.caption("전체 보기에서 선택한 목록")
    query = st.text_input(
        f"{title} 검색",
        value=state.detail_queries.get(name, ""),
        key=f"dg_detail_search_{name}",
        on_change=state.tabs.__setitem__,
        args=(name, 1),
    )
    state.detail_queries[name] = query
    columns = [("이름", lambda item: search_key(item.korean or item.original), False)]
    if counts is not None:
        columns.append(("등장 캐릭터 수", lambda item: counts[item.key], True))
    elif people:
        columns.append(("기록된 트로프 수", attrgetter("tropes"), True))
    ordered = ordered_rows(
        search_catalog(rows, query),
        columns,
        attrgetter("key"),
        state.sorts.get(name, ("이름", False)),
    )
    render_sort_headers(columns, state.sorts, state.tabs, name)
    if not ordered:
        st.info("표시할 항목이 없습니다.")
    with _page(ordered, name, state, 10) as page:
        for item in page:
            caption = (
                _work_ratio(counts[item.key], population)
                if counts is not None
                else f"기록된 트로프 {item.tropes:,}개"
                if item.kind == "character"
                else ""
            )
            _detail_row(state, item, name, caption, show_definition=scope == "overview")
    validate_panel(validate)


_detail_list_fragment = st.fragment(_detail_list)


def _detail_similarity(dataset, state, catalog, entry, validate):
    from trope_atlas.analysis.character_map import CharacterVectors
    from trope_atlas.ui.character_map import MapState, _similarity

    validate_panel(validate)
    similarity = state.detail_similarity
    if similarity is None or similarity.vectors.dataset is not dataset:
        similarity = state.detail_similarity = MapState(CharacterVectors(dataset))
    st.caption("유사도 범위 · 현재 승인된 스냅샷 전체")
    _similarity(
        similarity,
        state,
        catalog,
        entry.key,
        similarity.vectors.ids,
        validate,
        name="detail_similarity",
    )


def _clear_detail_selection(state, base):
    state.selected = tuple(key for key in state.selected if key in base)


def _render_detail_combination(state, entry, catalog, tropes, validate):
    base = (entry.key,) if entry.kind == "trope" else ()
    options = tuple(dict.fromkeys((*base, *state.selected)))
    with st.container(key="ta_detail_combination"):
        selection, choices = st.columns((1, 2))
        with selection, st.expander(f"선택한 트로프 {len(options)}개", expanded=True):
            st.caption("현재 편집 조합 · 분석에 적용하려면 조건 전달을 확인하세요.")
            if entry.kind == "work":
                st.caption(
                    f"전달 범위 · {entry.label} · {MEDIA[entry.medium]} · {entry.characters:,}명"
                )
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
            st.button(
                "선택 초기화",
                disabled=not state.selected,
                on_click=_clear_detail_selection,
                args=(state, base),
            )
            from trope_atlas.ui.portal import ANALYSIS, DISCOVERY

            for label, target, enabled in (
                ("연관성 분석으로 보내기", ANALYSIS, len(options) == 2),
                ("수동 조합 탐색으로 보내기", DISCOVERY, bool(options)),
            ):
                if st.button(
                    label,
                    disabled=not enabled,
                    on_click=_prepare,
                    args=(state, entry, target),
                ):
                    st.rerun()
        with choices:
            st.caption("이름으로 상세를 열고, 선택 버튼으로 조합을 편집하세요.")
            if base:
                available = [
                    trope for key, trope in catalog["trope"].items() if key != entry.key
                ]
                with _page(
                    search_catalog(available, ""), f"combo_{entry.key}", state
                ) as page:
                    for trope in page:
                        _link(state, trope, "combo", detail=True)
            else:
                _detail_list(
                    state, entry, tropes, "combo", "조합에 추가할 트로프", validate
                )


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
