import streamlit as st

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import DataLoadError, Dataset
from trope_atlas.data.demo import (
    DEMO_SOURCE,
    DEMO_V2_CREDIT,
    DEMO_V2_NAME,
    DEMO_V2_SOURCE,
)
from trope_atlas.ui import submission_scope
from trope_atlas.ui.analysis_filters import DEFAULT_CANDIDATE_MINIMUM
from trope_atlas.ui.browse import render_browse, render_detail, search_form
from trope_atlas.ui.character_map import DISPLAY, HIGHLIGHT, MAP, POPULATION, render_map
from trope_atlas.ui.eras import ERAS, render_eras
from trope_atlas.ui.resources import (
    DEMO_NOTICE,
    DEMO_V2_DETAILS,
    DEMO_V2_NOTICE,
    KIND_LABELS,
    MEDIA,
)
from trope_atlas.ui.workspace import Conditions, Workspace

ANALYSIS = "연관성 분석"
DISCOVERY = "캐릭터 유형 발견"
HOME = "홈"
MANAGEMENT = "데이터 관리"
SEARCH = "통합 검색"
ENTRIES = tuple(f"{label} 탐색" for label in KIND_LABELS.values())
MENU_GROUPS = (
    ("검색 및 탐색", (SEARCH, *ENTRIES), ("search", "person", "movie", "diamond")),
    ("캐릭터 유형 분석", (ANALYSIS, DISCOVERY), ("query_stats", "hub")),
    ("분석 결과 시각화", (MAP, ERAS), ("scatter_plot", "timeline")),
    (
        "데이터 및 안내",
        ("데이터 현황", "분석 방법", MANAGEMENT),
        ("database", "description", "settings"),
    ),
)


def available_route(route: str) -> str:
    return HOME if route == ERAS and not submission_scope.SHOW_ERAS else route


def navigate(route: str) -> None:
    route = available_route(route)
    if route == MANAGEMENT:
        st.session_state["dg_return_route"] = available_route(
            st.session_state.get("dg_route", HOME)
        )
    st.session_state["dg_route"] = route


def follow_link(workspace: Workspace, target: str) -> None:
    target = available_route(target)
    source = available_route(st.session_state.get("dg_route", HOME))
    if source != target or target == DISCOVERY:
        workspace.link_history.append((target, source, workspace.discovery_mode))
    navigate(target)


def render_link_back(workspace: Workspace, route: str) -> None:
    if not submission_scope.SHOW_ERAS:
        workspace.link_history[:] = [
            link for link in workspace.link_history if ERAS not in link[:2]
        ]
    if route == "상세" or not workspace.link_history:
        return
    target, source, mode = workspace.link_history[-1]
    if target == route and st.button(f"← {source} · 돌아가기", key="dg_link_back"):
        workspace.link_history.pop()
        if source == DISCOVERY:
            workspace.discovery_mode = mode
            st.session_state.pop("dg_discovery_mode", None)
        navigate(source)
        st.rerun()


def render_menu() -> str:
    route = available_route(st.session_state.get("dg_route", HOME))
    st.session_state["dg_route"] = route
    with st.sidebar, st.container(key="ta_menu"):
        st.header("Trope Atlas")
        _nav_button(HOME, "home", route)
        for title, pages, icons in MENU_GROUPS:
            st.html(f'<div class="ta-nav-heading">{title}</div>')
            for page, icon in zip(pages, icons, strict=True):
                if available_route(page) == page:
                    _nav_button(page, icon, route)
    return route


def _nav_button(page: str, icon: str, route: str) -> None:
    with st.container(key=f"ta_icon_{icon}"):
        st.button(
            page,
            key=f"dg_nav_{page}",
            type="primary" if route == page else "secondary",
            on_click=navigate,
            args=(page,),
            width="stretch",
        )


def render_portal(
    state: Workspace, dashboard, catalog, *, sources: set[str], metadata=None
) -> None:
    with st.container(key="ta_portal"):
        brand, links = st.columns((2, 3), vertical_alignment="center")
        brand.subheader("Trope Atlas")
        for col, page in zip(
            links.columns(3), (SEARCH, MANAGEMENT, "분석 방법"), strict=True
        ):
            col.button(
                page,
                key=f"ta_top_{page}",
                on_click=navigate,
                args=(page,),
                width="stretch",
            )
        if DEMO_V2_SOURCE in sources:
            st.caption(f"{DEMO_V2_NAME} · {DEMO_V2_NOTICE}")
        elif DEMO_SOURCE in sources:
            st.caption(DEMO_NOTICE)
        with st.container(key="ta_hero"):
            st.html(
                '<div class="ta-hero-text"><h1>캐릭터 유형을 발견하다</h1>'
                "<p>트로프 조합으로 캐릭터의 공통점과 변화를 탐색합니다.</p></div>"
            )
            search_form(state, catalog, metadata=metadata)
        dashboard(compact=True)
        cards = (
            (ENTRIES[0], "person", "캐릭터와 기록된 특성"),
            (ENTRIES[1], "movie", "작품별 등장인물"),
            (ENTRIES[2], "diamond", "서사 요소와 특성"),
            (DISCOVERY, "hub", "반복되는 트로프 조합"),
            (MAP, "scatter_plot", "전체 지도와 유사 캐릭터 탐색"),
            (ERAS, "timeline", "연대기와 캐릭터 유형 변천"),
        )
        with st.container(key="ta_home_cards"):
            for page, icon, description in cards:
                if available_route(page) != page:
                    continue
                with st.container(key=f"ta_card_{icon}"):
                    st.button(
                        f"**{page}**  \n{description}",
                        key=f"dg_home_{page}",
                        on_click=navigate,
                        args=(page,),
                        width="stretch",
                    )
        with st.expander("프로젝트 소개 · 분석 방법 · 데이터 현황 및 출처"):
            render_methods(DEMO_V2_SOURCE in sources)
            st.button(
                "데이터 현황",
                key="ta_portal_data",
                on_click=navigate,
                args=("데이터 현황",),
            )


def render_methods(v2: bool = False) -> None:
    if v2:
        st.write(DEMO_V2_DETAILS)
    st.write(
        "등장 비율(Support)은 분석 범위에서 트로프 또는 조합이 등장하는 캐릭터의 비율입니다."
    )
    st.write(
        "연관성(lift)은 관측 동시 등장 수를 독립일 때의 기대 등장 수로 나눈 값입니다."
    )
    st.write(
        "조건부 등장 비율(Confidence, A → B)은 A를 가진 캐릭터 중 B도 가진 비율입니다."
    )


def render_navigation(
    route: str,
    dataset: Dataset,
    workspace: Workspace,
    catalog,
    dashboard,
    analysis: StoreAnalysis | None = None,
) -> None:
    metadata = analysis.cache.store.metadata if analysis else None
    sources = {c.source_id for c in dataset.characters.values()}
    validate = analysis.validate if analysis else dataset.require_current_permission
    if route == HOME:
        render_portal(
            workspace,
            dashboard,
            catalog,
            sources=sources,
            metadata=metadata,
        )
    elif route == SEARCH:
        render_browse(dataset, workspace, catalog, metadata=metadata, validate=validate)
    elif route in ENTRIES:
        kind = tuple(KIND_LABELS)[ENTRIES.index(route)]
        render_browse(
            dataset, workspace, catalog, kind, metadata=metadata, validate=validate
        )
    elif route == "상세":
        render_detail(dataset, workspace, catalog, analysis)
    elif route == "데이터 현황":
        dashboard()
        if DEMO_V2_SOURCE in sources:
            st.caption(DEMO_V2_CREDIT)
            st.write(DEMO_V2_DETAILS)
    elif route == MAP:
        render_map(dataset, workspace, catalog, analysis)
    elif route == ERAS and submission_scope.SHOW_ERAS:
        render_eras(dataset, workspace, catalog, analysis)
    elif route == "분석 방법":
        st.header(route)
        render_methods(DEMO_V2_SOURCE in sources)


@st.dialog("분석 조건 전달", on_dismiss="ignore")
def confirm_transfer(
    workspace: Workspace, catalog, validate, trope_labels, work_labels
) -> None:
    try:
        validate()
    except (OSError, DataLoadError, RuntimeError):
        workspace.clear_transfer()
        st.rerun()
    pending = workspace.transfer
    if pending is None:
        return
    labels = catalog["trope"]
    works = catalog["work"]
    target = workspace.transfer_target or ANALYSIS
    if available_route(target) != target:
        workspace.clear_transfer()
        st.rerun()
    detail_focus = workspace.detail_transfer_focus
    if target == MAP and isinstance(detail_focus, str):
        st.caption("현재 표시 범위 밖의 캐릭터를 보려면 지도 범위를 전체로 변경합니다.")
        cancel, confirm = st.columns(2)
        if cancel.button("취소", key="dg_transfer_cancel"):
            workspace.clear_transfer()
            st.rerun()
        if confirm.button("보내기", key="dg_transfer_confirm"):
            try:
                validate()
            except (OSError, DataLoadError, RuntimeError):
                workspace.clear_transfer()
                st.rerun()
            workspace.map_incoming = (Conditions(), HIGHLIGHT)
            workspace.detail_map_focus = detail_focus
            workspace.clear_transfer()
            follow_link(workspace, MAP)
            st.rerun()
        return
    st.caption(f"선택한 조건을 {target}에 적용합니다.")
    default = Conditions(AnalysisFilters(min_cooccurrence=DEFAULT_CANDIDATE_MINIMUM))
    retained = workspace.edits.get(target, workspace.applied.get(target, default))
    if target == MAP and workspace.character_map:
        current = workspace.character_map.conditions
        retained = Conditions(current.filters, current.tropes)
    elif target == ERAS and workspace.eras:
        retained = workspace.eras.conditions
    if workspace.transfer_has_edits:
        st.caption(
            "현재 적용된 분석 조건을 전달합니다. 미적용 편집 내용은 포함되지 않습니다."
        )
    if workspace.transfer_context:
        st.caption(workspace.transfer_context)
    accept_exclusion = True
    if workspace.transfer_exclusion:
        st.warning(workspace.transfer_exclusion)
        accept_exclusion = st.checkbox(
            "제외되는 조건을 확인했습니다", key="dg_transfer_exclusion"
        )
    reset_era_view = False
    if target == ERAS and isinstance(detail_focus, tuple):
        work, year = detail_focus
        st.caption(f"{works[work].label} · {year}년 선택")
        if workspace.eras and (
            retained.tropes
            or (
                workspace.eras.period
                and not workspace.eras.period[0] <= year <= workspace.eras.period[1]
            )
        ):
            reset_era_view = st.checkbox(
                "대상 연도를 표시할 수 있도록 기존 기준 조합과 제한 기간 해제",
                key="dg_transfer_era_view",
                help="체크를 해제하면 기존 조건에 따라 선택한 작품이 연대기에서 숨겨질 수 있습니다.",
            )
    if target == ERAS and workspace.eras:
        era = workspace.eras
        if era.period:
            st.caption(f"대상 적용 기간 {era.period[0]}–{era.period[1]}년")
        if era.extra:
            st.caption(
                "대상의 비교 조합 · "
                + " + ".join(trope_labels[key] for key in era.extra)
            )
    retained_works = retained.filters.work_keys
    retained_work_text = (
        "전체"
        if retained_works is None
        else ", ".join(work_labels[key] for key in retained_works) or "선택 없음"
    )
    retained_trope_text = (
        " + ".join(trope_labels[key] for key in retained.tropes) or "선택 없음"
    )
    st.caption(
        f"해제 시 유지되는 대상 값 · 매체 {MEDIA[retained.filters.medium]} · "
        f"작품 {retained_work_text} · 조합 {retained_trope_text} · "
        f"최소 등장 {retained.filters.min_cooccurrence:,}명"
    )
    include_tropes = st.checkbox(
        "트로프 조합 전달",
        value=not workspace.transfer_scope_only,
        key="dg_transfer_include_tropes",
        disabled=workspace.transfer_work_only,
        help="작품에서 전달하는 조건은 해당 작품 범위입니다."
        if workspace.transfer_work_only
        else None,
    )
    tropes = st.multiselect(
        "조합",
        tuple(labels),
        default=list(pending.tropes),
        format_func=trope_labels.__getitem__,
        key="dg_transfer_tropes",
        placeholder="항목을 선택하세요",
        disabled=not include_tropes,
    )
    st.caption(f"조합 {len(tropes):,}개")
    include_works = st.checkbox(
        "작품 범위 전달",
        value=not workspace.transfer_tropes_only,
        key="dg_transfer_include_works",
        disabled=workspace.transfer_tropes_only,
        help="출발 화면에서 선택한 조건은 트로프 조합입니다."
        if workspace.transfer_tropes_only
        else None,
    )
    work_keys = st.multiselect(
        "작품 범위",
        tuple(works),
        default=list(pending.filters.work_keys or ()),
        format_func=work_labels.__getitem__,
        key="dg_transfer_works",
        placeholder="항목을 선택하세요",
        disabled=not include_works,
    )
    all_works = st.checkbox(
        "모든 작품",
        value=pending.filters.work_keys is None,
        key="dg_transfer_all_works",
        disabled=not include_works or bool(work_keys),
    )
    st.caption(
        "작품 전체" if all_works and not work_keys else f"작품 {len(work_keys):,}개"
    )
    include_medium = st.checkbox(
        "매체 범위 전달",
        value=not workspace.transfer_tropes_only,
        key="dg_transfer_include_medium",
        disabled=workspace.transfer_tropes_only,
        help="출발 화면에서 별도의 매체 조건을 전달하지 않습니다."
        if workspace.transfer_tropes_only
        else None,
    )
    media = tuple(MEDIA)
    medium = st.selectbox(
        "매체 범위",
        media,
        index=media.index(pending.filters.medium),
        format_func=MEDIA.__getitem__,
        key="dg_transfer_medium",
        disabled=not include_medium,
    )
    minimum = pending.filters.min_cooccurrence
    selected_tropes = (
        tuple(dict.fromkeys(tropes)) if include_tropes else retained.tropes
    )
    current_mode = (
        workspace.character_map.conditions.mode
        if workspace.character_map
        else HIGHLIGHT
    )
    mode = current_mode
    if target == MAP and include_tropes and selected_tropes:
        mode = st.selectbox(
            "전체 AND 조건을 지도에 적용하는 방식",
            (HIGHLIGHT, DISPLAY, POPULATION),
            index=None,
            placeholder="적용 방식을 선택하세요",
            key="d5_transfer_mode",
            help="강조는 색상을 바꾸고, 표시는 보이는 점을 좁히며, 분모 제한은 분석 모집단을 좁힙니다.",
        )
    include_minimum = False
    if target in (MAP, ERAS):
        st.caption(
            "최소 등장 캐릭터 수는 대상 화면의 분석 범위 조건으로 지원되지 않아 제외됩니다."
        )
    elif not (workspace.transfer_tropes_only or workspace.transfer_work_only):
        include_minimum = st.checkbox(
            f"최소 등장 캐릭터 수 전달 · {minimum:,}명",
            value=True,
            key="dg_transfer_include_minimum",
        )
    valid_pair = target != ANALYSIS or len(selected_tropes) == 2
    if not valid_pair:
        st.info("연관성 분석에는 서로 다른 트로프 2개가 필요합니다.")
    cancel, confirm = st.columns(2)
    if cancel.button("취소", key="dg_transfer_cancel"):
        workspace.clear_transfer()
        st.rerun()
    if confirm.button(
        "보내기",
        key="dg_transfer_confirm",
        disabled=mode is None or not valid_pair or not accept_exclusion,
    ):
        try:
            validate()
        except (OSError, DataLoadError, RuntimeError):
            workspace.clear_transfer()
            st.rerun()
        selected_keys = None if all_works and not work_keys else tuple(work_keys)
        chosen = Conditions(
            AnalysisFilters(
                medium=medium if include_medium else retained.filters.medium,
                works=() if include_works else retained.filters.works,
                work_keys=selected_keys
                if include_works
                else retained.filters.work_keys,
                min_cooccurrence=minimum
                if include_minimum
                else retained.filters.min_cooccurrence,
            ),
            selected_tropes,
        )
        if target == MAP:
            workspace.map_incoming = (chosen, mode)
        elif target in (DISCOVERY, ERAS):
            workspace.incoming[target] = chosen
            if (
                target == ERAS
                and isinstance(detail_focus, tuple)
                and include_works
                and (selected_keys is None or detail_focus[0] in selected_keys)
            ):
                workspace.detail_era_focus = (*detail_focus, reset_era_view)
        else:
            workspace.applied[target] = chosen
            st.session_state["dg_analysis_seed"] = True
        workspace.clear_transfer()
        follow_link(workspace, target)
        st.rerun()
