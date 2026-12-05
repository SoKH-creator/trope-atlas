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


def navigate(route: str) -> None:
    if route == MANAGEMENT:
        st.session_state["dg_return_route"] = st.session_state.get("dg_route", HOME)
    st.session_state["dg_route"] = route


def render_menu() -> str:
    route = st.session_state.get("dg_route", HOME)
    with st.sidebar, st.container(key="ta_menu"):
        st.header("Trope Atlas")
        _nav_button(HOME, "home", route)
        for title, pages, icons in MENU_GROUPS:
            st.html(f'<div class="ta-nav-heading">{title}</div>')
            for page, icon in zip(pages, icons, strict=True):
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
            (MAP, "scatter_plot", "전체 지도와 X/Y 특성 비교"),
            (ERAS, "timeline", "연대기와 캐릭터 유형 변천"),
        )
        with st.container(key="ta_home_cards"):
            for page, icon, description in cards:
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
    if route == HOME:
        render_portal(
            workspace,
            dashboard,
            catalog,
            sources=sources,
            metadata=metadata,
        )
    elif route == SEARCH:
        render_browse(dataset, workspace, catalog, metadata=metadata)
    elif route in ENTRIES:
        kind = tuple(KIND_LABELS)[ENTRIES.index(route)]
        render_browse(dataset, workspace, catalog, kind, metadata=metadata)
    elif route == "상세":
        render_detail(dataset, workspace, catalog, analysis)
    elif route == "데이터 현황":
        dashboard()
        if DEMO_V2_SOURCE in sources:
            st.caption(DEMO_V2_CREDIT)
            st.write(DEMO_V2_DETAILS)
    elif route == MAP:
        render_map(dataset, workspace, catalog, analysis)
    elif route == ERAS:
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
        workspace.transfer = None
        workspace.transfer_target = None
        workspace.transfer_has_edits = False
        workspace.transfer_scope_only = False
        workspace.detail_transfer_focus = None
        st.rerun()
    pending = workspace.transfer
    if pending is None:
        return
    labels = catalog["trope"]
    works = catalog["work"]
    target = workspace.transfer_target or ANALYSIS
    detail_focus = workspace.detail_transfer_focus
    if target == MAP and isinstance(detail_focus, str):
        st.caption("현재 표시 범위 밖의 캐릭터를 보려면 지도 범위를 전체로 변경합니다.")
        cancel, confirm = st.columns(2)
        if cancel.button("취소", key="dg_transfer_cancel"):
            workspace.transfer = None
            workspace.transfer_target = None
            workspace.detail_transfer_focus = None
            st.rerun()
        if confirm.button("보내기", key="dg_transfer_confirm"):
            workspace.map_incoming = (Conditions(), HIGHLIGHT)
            workspace.detail_map_focus = detail_focus
            workspace.transfer = None
            workspace.transfer_target = None
            workspace.detail_transfer_focus = None
            navigate(MAP)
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
    if target == ERAS and isinstance(detail_focus, tuple):
        work, year = detail_focus
        st.caption(f"{works[work].label} · {year}년 선택")
    elif target == ERAS and workspace.transfer_scope_only:
        st.caption(
            "기본 전달 범위는 매체와 작품입니다. 지도 AND 조건을 기준 조합으로 적용하려면 조합 전달을 선택하세요. 시대별 분모는 매체와 작품으로 계산합니다."
        )
    st.caption(
        "해제한 조건은 대상 화면의 기존 편집값, 적용값 또는 기본값을 유지합니다."
    )
    include_tropes = st.checkbox(
        "트로프 조합 전달",
        value=not workspace.transfer_scope_only,
        key="dg_transfer_include_tropes",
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
        "작품 범위 전달", value=True, key="dg_transfer_include_works"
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
        "매체 범위 전달", value=True, key="dg_transfer_include_medium"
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
    mode = None
    if target == MAP:
        mode = st.selectbox(
            "전체 AND 조건을 지도에 적용하는 방식",
            (HIGHLIGHT, DISPLAY, POPULATION),
            index=None,
            key="d5_transfer_mode",
            help="매체와 작품은 분석 범위에 적용합니다. X/Y축 구성은 별도로 설정합니다.",
        )
        include_minimum = False
    elif target == ERAS:
        include_minimum = False
    else:
        include_minimum = st.checkbox(
            f"최소 등장 캐릭터 수 전달 · {minimum:,}명",
            value=True,
            key="dg_transfer_include_minimum",
        )
    cancel, confirm = st.columns(2)
    if cancel.button("취소", key="dg_transfer_cancel"):
        workspace.transfer = None
        workspace.transfer_target = None
        workspace.transfer_has_edits = False
        workspace.transfer_scope_only = False
        workspace.detail_transfer_focus = None
        st.rerun()
    if confirm.button(
        "보내기", key="dg_transfer_confirm", disabled=target == MAP and mode is None
    ):
        try:
            validate()
        except (OSError, DataLoadError, RuntimeError):
            workspace.transfer = None
            workspace.transfer_target = None
            workspace.transfer_scope_only = False
            workspace.detail_transfer_focus = None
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
            tuple(tropes) if include_tropes else retained.tropes,
        )
        if target == MAP:
            workspace.map_incoming = (chosen, mode)
        elif target in (DISCOVERY, ERAS):
            workspace.incoming[target] = chosen
            if target == ERAS and isinstance(detail_focus, tuple):
                workspace.detail_era_focus = detail_focus
        else:
            workspace.applied[target] = chosen
            st.session_state["dg_analysis_seed"] = True
        workspace.transfer = None
        workspace.transfer_target = None
        workspace.transfer_has_edits = False
        workspace.transfer_scope_only = False
        workspace.detail_transfer_focus = None
        navigate(target)
        st.rerun()
