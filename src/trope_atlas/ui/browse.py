"""Portal search, bounded browse views and linked entity details."""

from dataclasses import replace

import streamlit as st

from trope_atlas.analysis import AnalysisFilters, analyze_expansion
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Dataset
from trope_atlas.data.demo import DEMO_SOURCE
from trope_atlas.data.metadata import MetadataRepository
from trope_atlas.ui.catalog import Entry, Kind, search_catalog
from trope_atlas.ui.resources import KIND_LABELS, MEDIA, SEARCH_EMPTY
from trope_atlas.ui.workspace import Conditions, Workspace

_PAGE_SIZE = 12


def _search_submit(state: Workspace, route: str) -> None:
    state.query = st.session_state["dg_search"]
    state.tabs.clear()
    state.previews.clear()
    for key in list(st.session_state):
        if key.startswith(("dg_page_browse", "dg_preview_")) or key == "dg_kind":
            del st.session_state[key]
    st.session_state["dg_route"] = route


def search_form(
    state: Workspace, route: str = "통합 검색", *, compact: bool = False
) -> None:
    with st.form("dg_search_form", border=False):
        field, submit = st.columns((5, 1), vertical_alignment="bottom")
        field.text_input(
            "검색어",
            value=state.query,
            key="dg_search",
            placeholder="캐릭터 · 작품 · 트로프 검색",
            label_visibility="collapsed" if compact else "visible",
        )
        submit.form_submit_button(
            "검색",
            on_click=_search_submit,
            args=(state, route),
            width="stretch",
        )


def open_detail(state: Workspace, entry: Entry) -> None:
    if state.history and state.history[-1][1] == (entry.kind, entry.key):
        return
    state.history.append((st.session_state["dg_route"], (entry.kind, entry.key)))
    st.session_state["dg_route"] = "상세"


def _back(state: Workspace) -> None:
    route, _ = state.history.pop()
    st.session_state["dg_route"] = route


def _page(rows, name: str, state: Workspace):
    pages = max(1, (len(rows) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    current = min(state.tabs.get(name, 1), pages)
    if pages > 1:
        current = st.number_input(
            "페이지",
            1,
            pages,
            value=current,
            key=f"dg_page_{name}",
        )
    state.tabs[name] = current
    offset = (current - 1) * _PAGE_SIZE
    return rows[offset : offset + _PAGE_SIZE]


def _description(entry: Entry, catalog, population: int) -> str:
    medium = MEDIA.get(entry.medium, "")
    if entry.kind == "character":
        return (
            f"{catalog['work'][entry.work].label} · {medium} · 트로프 {entry.tropes}개"
        )
    if entry.kind == "work":
        year = (
            f"가상 공개 {entry.year}년"
            if entry.year is not None
            else "공개 연도 미확인"
        )
        return (
            f"{medium} · {year} · 캐릭터 {entry.characters}명 · 트로프 {entry.tropes}개"
        )
    return (
        f"캐릭터 {entry.characters}명 · 작품 {entry.works}개 · "
        f"등장 비율 {entry.characters / population:.1%} (전체 {population}명 기준)"
        if population
        else "등장 비율 미확인"
    )


def _toggle(state: Workspace, key: str) -> None:
    if key in state.selected:
        state.selected = tuple(item for item in state.selected if item != key)
    else:
        state.selected = (*state.selected, key)


def _link(state: Workspace, entry: Entry, scope: str, label: str | None = None) -> None:
    line = st.columns((4, 1)) if entry.kind == "trope" else (st.container(),)
    with line[0]:
        st.button(
            label or entry.label,
            key=f"dg_open_{scope}_{entry.key}",
            on_click=open_detail,
            args=(state, entry),
        )
    if entry.kind == "trope":
        with line[1]:
            st.button(
                "− 제거" if entry.key in state.selected else "+ 선택",
                key=f"dg_add_{scope}_{entry.key}",
                on_click=_toggle,
                args=(state, entry.key),
            )


def _filter_changed(state: Workspace) -> None:
    state.tabs.clear()
    state.previews.clear()
    state.medium = st.session_state["dg_browse_medium"]
    state.sort = st.session_state["dg_browse_sort"]
    for key in list(st.session_state):
        if key.startswith(("dg_page_browse", "dg_preview_")):
            del st.session_state[key]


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
    state: Workspace,
    catalog,
    kind: Kind | None = None,
    *,
    metadata: MetadataRepository | None = None,
) -> None:
    st.header("통합 검색" if kind is None else f"{KIND_LABELS[kind]} 탐색")
    search_form(state, "통합 검색" if kind is None else f"{KIND_LABELS[kind]} 탐색")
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
            ("이름", "빈도"),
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
        tab = st.radio(
            "검색 유형",
            ("전체", *KIND_LABELS.values()),
            horizontal=True,
            key="dg_kind",
            index=state.tabs.get("kind", 0),
        )
        state.tabs["kind"] = ("전체", *KIND_LABELS.values()).index(tab)
        if tab == "전체":
            for column, (candidate, (rows, _)) in zip(
                st.columns(3), groups.items(), strict=True
            ):
                with column, st.container(border=True):
                    st.subheader(KIND_LABELS[candidate])
                    st.caption(f"전체 일치 {len(rows):,}개")
                    for entry in rows[:3]:
                        _link(state, entry, "group")
                    if rows:
                        st.button(
                            f"{KIND_LABELS[candidate]} 전체 보기",
                            key=f"dg_all_{candidate}",
                            on_click=_select_kind,
                            args=(state, candidate),
                        )
        else:
            candidate = next(key for key, title in KIND_LABELS.items() if title == tab)
            rows, reviewed = groups[candidate]
            _results(state, catalog, candidate, rows, preview=True, reviewed=reviewed)
        if not any(rows for rows, _ in groups.values()):
            st.info(SEARCH_EMPTY)
        return
    rows, reviewed = _matches(kind, catalog, state, metadata)
    _results(state, catalog, kind, rows, preview=False, reviewed=reviewed)


def _select_kind(state: Workspace, kind: Kind) -> None:
    st.session_state["dg_kind"] = KIND_LABELS[kind]
    state.tabs["kind"] = list(KIND_LABELS).index(kind) + 1


def _results(
    state: Workspace, catalog, kind: Kind, rows, *, preview: bool, reviewed: dict
) -> None:
    st.caption(f"전체 일치 {len(rows):,}개")
    page = _page(rows, f"browse_{kind}", state)
    if not page:
        st.info(SEARCH_EMPTY)
        return
    population = len(catalog["character"])
    results, inspector = st.columns((3, 2)) if preview else (st.container(), None)
    if preview:
        with inspector.container(border=True, key="ta_search_preview"):
            labels = {entry.key: _result_label(entry, catalog) for entry in page}
            keys = list(labels)
            previous = state.previews.get(kind)
            selected = st.selectbox(
                "상세 미리보기",
                keys,
                index=keys.index(previous) if previous in labels else None,
                format_func=labels.__getitem__,
                key=f"dg_preview_{kind}",
            )
            state.previews[kind] = selected
            if selected is not None:
                st.info(_description(catalog[kind][selected], catalog, population))
    with results:
        if kind == "trope":
            st.dataframe(
                [
                    {
                        "트로프": e.label,
                        "캐릭터 수": e.characters,
                        "작품 수": e.works,
                        "등장 비율": e.characters / population,
                    }
                    for e in page
                ],
                hide_index=True,
                column_config={
                    "등장 비율": st.column_config.NumberColumn(format="percent")
                },
            )
            st.caption(f"등장 비율 분모 · 전체 캐릭터 {population:,}명")
        for entry in page:
            with st.container(border=kind != "trope"):
                _link(state, entry, "results", _result_label(entry, catalog))
                if entry.key in reviewed:
                    match = reviewed[entry.key]
                    st.caption(
                        f"일치 명칭 · {match.matched_label} · 출처 {match.source_id}"
                    )
                if kind != "trope":
                    st.caption(_description(entry, catalog, population))


def _result_label(entry: Entry, catalog) -> str:
    if entry.kind == "character":
        work = catalog["work"][entry.work]
        text = f"{entry.label} · {work.label} · {MEDIA[entry.medium]}"
    elif entry.kind == "work":
        text = f"{entry.label} · {MEDIA[entry.medium]}"
    else:
        text = entry.label
    return f"{text} · {entry.source}" if entry.source != DEMO_SOURCE else text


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
        st.header(entry.label)
        st.caption(_description(entry, catalog, len(dataset.characters)))
    characters, tropes = _related(dataset, entry, catalog)
    overview, related, combination = st.tabs(("개요", "관련 데이터", "조합 탐색"))
    with overview:
        if kind == "trope":
            st.write("정의 미확인")
            with st.expander("연관 트로프"):
                if st.checkbox("동시 등장 트로프 보기", key=f"dg_cooccurring_{key}"):
                    result = (
                        analysis.expansion((key,), sort_by="count")
                        if analysis
                        else analyze_expansion(dataset, (key,), sort_by="count")
                    )
                    if not result.candidates:
                        st.info("동시 등장한 트로프가 없습니다.")
                    for candidate in result.candidates[:_PAGE_SIZE]:
                        other = catalog["trope"][
                            dataset.stable_trope_id(candidate.trope)
                        ]
                        _link(state, other, "cooccurring")
                        st.caption(
                            f"동시 등장 {candidate.count:,}명 · 전체 {result.character_count:,}명 기준"
                        )
        else:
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
                for trope in _page(ranked, f"overview_{key}", state):
                    _link(state, trope, "overview")
                    count = len(dataset.trope_id_to_characters[trope.key] & members)
                    st.caption(
                        f"작품 내 {count:,}/{len(members):,}명 ({count / len(members):.1%}) · "
                        f"전체 {trope.characters:,}/{len(dataset.characters):,}명"
                    )
                st.subheader("기록된 트로프가 많은 캐릭터")
                for character in search_catalog(characters, "", sort="빈도")[:3]:
                    _link(state, character, "work_main")
            else:
                for trope in _page(tropes, f"overview_{key}", state):
                    _link(state, trope, "overview")
        with st.expander("출처 및 근거"):
            st.write(
                "소금유리 연대기 가상 설정"
                if entry.source == DEMO_SOURCE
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
            _link(state, catalog["work"][entry.work], "character_work")
            st.subheader("같은 작품의 캐릭터")
        elif kind == "trope":
            st.subheader("등장 작품")
            works = search_catalog(
                {char.work: catalog["work"][char.work] for char in characters}.values(),
                "",
            )
            for work in _page(works, f"works_{key}", state):
                _link(state, work, "related_works")
        else:
            st.subheader("작품 트로프")
            for trope in _page(tropes, f"work_tropes_{key}", state):
                _link(state, trope, "related_tropes")
            st.subheader(f"작품 캐릭터 · {len(characters):,}명")
        for character in _page(characters, f"chars_{key}", state):
            _link(state, character, "related_chars", _result_label(character, catalog))
    with combination:
        with st.expander("조합 준비", expanded=True):
            st.caption("이름으로 상세를 열고, 선택 버튼으로 조합을 편집하세요.")
            options = (
                tuple(dict.fromkeys((key, *state.selected)))
                if kind == "trope"
                else state.selected
            )
            if options:
                st.write(" + ".join(catalog["trope"][trope].label for trope in options))
            if kind == "trope":
                st.caption("다른 트로프를 탐색해 조합에 추가할 수 있습니다.")
            for trope in _page(tropes, f"combo_{key}", state):
                _link(state, trope, "combo")
            st.button("연관성 분석으로 보내기", on_click=_prepare, args=(state, entry))
