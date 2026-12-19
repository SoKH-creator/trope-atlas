from functools import partial

import streamlit as st

from trope_atlas.analysis import (
    AnalysisFilters,
    DatasetSummary,
    analyze_association,
    summarize_dataset,
)
from trope_atlas.analysis.cache import SnapshotChanged, digest
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import (
    DataLoadError,
    Dataset,
    SQLiteStore,
    load_csv,
    load_csvs,
)
from trope_atlas.data.demo import (
    DEMO_FILES,
    DEMO_MEDIA,
    DEMO_SOURCE,
    DEMO_V2_FILES,
    DEMO_V2_HASHES,
    DEMO_V2_NAME,
    DEMO_V2_SOURCE,
)
from trope_atlas.data.local_confirmation import register_csv, revoke_csv
from trope_atlas.data.paths import REPO_ROOT
from trope_atlas.ui.analysis_filters import (
    DEFAULT_CANDIDATE_MINIMUM,
    render_candidate_minimum,
    render_scope_filters,
    reset_analysis_filters,
    reset_filter_draft,
    retain_work_selection,
    work_labels,
)
from trope_atlas.ui.browse import open_detail
from trope_atlas.ui.catalog import build_catalog
from trope_atlas.ui.comparison import WORK_GROUPS, render_comparison
from trope_atlas.ui.discovery import (
    render_automatic_controls,
    render_discovery,
    reset_discovery,
)
from trope_atlas.ui.explorer import (
    EXPANSION_APPLIED,
    apply_expansion,
    render_evidence,
    render_expansion,
    render_expansion_controls,
    reset_evidence,
    retain_expansion_selection,
    validate_panel,
)
from trope_atlas.ui.guidance import render_data_guidance, render_data_intro
from trope_atlas.ui.labels import trope_label
from trope_atlas.ui.portal import (
    ANALYSIS,
    DISCOVERY,
    ENTRIES,
    ERAS,
    HOME,
    MANAGEMENT,
    MAP,
    SEARCH,
    available_route,
    confirm_transfer,
    render_link_back,
    render_menu,
    render_navigation,
)
from trope_atlas.ui.resources import (
    ASSOCIATION_GUIDANCE,
    CONFIDENCE,
    DEMO_NOTICE,
    DEMO_V2_NOTICE,
    EXPECTED,
    LIFT,
    MEDIA,
    SUPPORT,
    TROPE_A,
    TROPE_B,
    TROPE_SELECTION_REMOVED,
)
from trope_atlas.ui.start_settings import load_start_choice, save_start_choice
from trope_atlas.ui.theme import LIFT_COLORS, MEDIA_COLORS, render_styles
from trope_atlas.ui.workspace import Conditions, Workspace

_ROOT = REPO_ROOT
_DATASET = "d1_synthetic_dataset"
_SUMMARY = "d1_synthetic_summary"
_STORE_SOURCE = "로컬 SQLite"
_DEMO_SOURCE = "소금유리 연대기 시연"
_SYNTHETIC_SOURCES = (DEMO_V2_NAME, _DEMO_SOURCE, "합성 예제", "매체 비교 합성 예제")
_BLOCKED = "SOURCE_PERMISSION_BLOCKED: 권한이 확인된 합성 예제를 선택하세요."


def _load_dataset(source: str) -> Dataset:
    if source == DEMO_V2_NAME:
        return load_csvs(DEMO_V2_FILES, media=DEMO_MEDIA)
    if source == _DEMO_SOURCE:
        return load_csvs(DEMO_FILES, media=DEMO_MEDIA)
    if source == "합성 예제":
        return load_csv(_ROOT / "examples" / "characters.csv")
    if source == "매체 비교 합성 예제":
        examples = _ROOT / "examples"
        return load_csvs(
            (examples / "demo_animated.csv", examples / "demo_live.csv"),
            media=("animated", "live"),
        )
    raise DataLoadError(_BLOCKED)


def render_home() -> None:
    st.set_page_config(page_title="Trope Atlas", layout="wide")
    sources = (*_SYNTHETIC_SOURCES, _STORE_SOURCE)
    active = st.session_state.get(_DATASET) is not None
    route = render_menu() if active else HOME
    width = (
        1200
        if route in (ANALYSIS, DISCOVERY, MAP, ERAS)
        else (1040 if route in (SEARCH, *ENTRIES, "상세") else 960)
    )
    render_styles(width, navigation=active)
    if not active:
        render_data_intro()
    show_controls = not active or route == MANAGEMENT
    reuse = False
    remember = False
    if show_controls:
        if route == MANAGEMENT:
            st.header(MANAGEMENT)
        try:
            saved = load_start_choice(sources)
        except (OSError, RuntimeError, ValueError):
            st.warning(
                "저장된 시작 설정을 사용할 수 없습니다. 데이터를 다시 선택하세요."
            )
            saved = None
        if not active and saved:
            reuse = st.button("준비된 데이터로 시작", type="primary")
            source_area = st.expander("데이터 다시 선택")
        else:
            source_area = st.container()
        source_options = (*sources, "로컬 ALOHA")
        current_source = st.session_state.get("data_source", saved or DEMO_V2_NAME)
        source = source_area.radio(
            "데이터 원본",
            source_options,
            index=source_options.index(current_source),
            key="dg_source",
            format_func=lambda option: (
                f"{option} (v1 · 기존 시연)" if option == _DEMO_SOURCE else option
            ),
        )
        if reuse:
            source = saved
    else:
        source = st.session_state["data_source"]
    allowed = source in sources
    if show_controls and source == _DEMO_SOURCE:
        source_area.caption(DEMO_NOTICE)
    elif show_controls and source == DEMO_V2_NAME:
        source_area.caption(DEMO_V2_NOTICE)
    reload_requested = reuse
    if show_controls:
        reload_requested = (
            source_area.button(
                "데이터 확인", disabled=not allowed, key="dg_load", type="primary"
            )
            or reuse
        )
        remember = source_area.checkbox("다음 시작에 이 선택 저장", key="dg_remember")
    if show_controls and source == _STORE_SOURCE:
        reload_requested = _local_csv_controls() or reload_requested
    if not allowed:
        source_area.info(_BLOCKED)
        source_area.caption(
            "로컬 ALOHA는 출처 안내용입니다. CSV 등록은 로컬 SQLite에서 진행합니다."
        )
        source_area.link_button(
            "ALOHA 연구진 배포 페이지", "https://cs.uwaterloo.ca/~jhoey/research/aloha/"
        )
    if not active:
        render_data_guidance()
    if (
        active
        and route == MANAGEMENT
        and not reload_requested
        and allowed
        and source != st.session_state["data_source"]
    ):
        return
    source_changed = st.session_state.get("data_source") != source
    st.session_state.pop("dataset", None)
    st.session_state.pop("dataset_summary", None)
    if reload_requested or source_changed or not allowed:
        st.session_state.pop(_DATASET, None)
        st.session_state.pop(_SUMMARY, None)
        st.session_state.pop("_d1_session_receipt", None)
        st.session_state.pop("data_load_error", None)
        if source_changed or not allowed:
            st.session_state.pop("trope_a", None)
            st.session_state.pop("trope_b", None)
        reset_analysis_filters(keep_works=not source_changed)
        if source_changed:
            for group in WORK_GROUPS:
                st.session_state.pop(group, None)
        reset_discovery()
        reset_evidence(keep_expansion=not source_changed and allowed)
        if source_changed or not allowed:
            _reset_workspace()
        st.session_state["data_source"] = source
    if not allowed:
        return
    if reload_requested:
        try:
            analysis = (
                StoreAnalysis.load(SQLiteStore()) if source == _STORE_SOURCE else None
            )
            dataset = analysis.dataset if analysis else _load_dataset(source)
            dataset.require_current_permission()
            summary = analysis.summary() if analysis else summarize_dataset(dataset)
        except (OSError, ValueError, RuntimeError) as error:
            st.session_state["data_load_error"] = f"데이터 로딩 실패 — {error}"
        else:
            st.session_state[_DATASET] = dataset
            st.session_state[_SUMMARY] = summary
            st.session_state["_d1_session_receipt"] = (dataset, summary, analysis)
            if remember:
                try:
                    save_start_choice(source)
                except (OSError, RuntimeError, ValueError):
                    st.warning(
                        "시작 설정을 저장할 수 없습니다. 현재 데이터는 사용할 수 있습니다."
                    )
            if show_controls and route == MANAGEMENT:
                route = available_route(st.session_state.get("dg_return_route", HOME))
                if source_changed:
                    route = HOME
                st.session_state["dg_route"] = route
    if reload_requested and st.session_state.get(_DATASET) is not None:
        st.rerun()
    if error_message := st.session_state.get("data_load_error"):
        st.error(error_message)
        return
    dataset = st.session_state.get(_DATASET)
    if dataset is None:
        st.info("데이터 원본을 고르고 데이터 확인을 누르세요.")
        return

    receipt = st.session_state.get("_d1_session_receipt")
    display = st.empty()
    try:
        if receipt is None or len(receipt) != 3 or receipt[0] is not dataset:
            raise DataLoadError(_BLOCKED)
        _, summary, analysis = receipt
        dataset.require_current_permission()
        if source == _STORE_SOURCE:
            if not isinstance(analysis, StoreAnalysis):
                raise DataLoadError(_BLOCKED)
            if analysis.cache.store.path != SQLiteStore().path:
                raise DataLoadError(
                    "STORE_SNAPSHOT_CHANGED: 데이터 확인을 다시 누르세요."
                )
            try:
                analysis.validate()
            except SnapshotChanged:
                route = HOME
                analysis = StoreAnalysis.load(analysis.cache.store)
                dataset = analysis.dataset
                summary = analysis.summary()
                st.session_state[_DATASET] = dataset
                st.session_state[_SUMMARY] = summary
                st.session_state["_d1_session_receipt"] = (dataset, summary, analysis)
        with display.container():
            _render_dataset(dataset, summary, analysis, route)
            if analysis:
                analysis.validate()
    except (OSError, DataLoadError, RuntimeError) as error:
        display.empty()
        st.session_state.pop(_DATASET, None)
        st.session_state.pop(_SUMMARY, None)
        st.session_state.pop("_d1_session_receipt", None)
        reset_discovery()
        reset_evidence()
        _reset_workspace()
        st.error(f"데이터 로딩 실패 — {error}")


def _local_csv_controls() -> bool:
    with st.expander("내 CSV 등록 또는 철회"):
        with st.form("local_csv_confirmation"):
            path = st.text_input("CSV 절대 경로")
            namespace = st.text_input("출처 식별자", placeholder="user:my-data")
            medium = st.selectbox(
                "CSV 매체",
                ("unknown", "animated", "live"),
                format_func=MEDIA.__getitem__,
            )
            confirmed = st.checkbox(
                "이 CSV를 로컬에서 읽고 변환·분석할 수 있음을 확인합니다."
            )
            st.caption(
                "권리 상태는 미확인으로 유지됩니다. 공개·번역 허가는 별도입니다."
            )
            register = st.form_submit_button("등록 및 가져오기")
            revoke = st.form_submit_button("출처 확인 철회")
        try:
            if register:
                grant = register_csv(path, namespace, confirmed=confirmed)
                SQLiteStore().ingest_csvs((grant.path,), media=(medium,))
                st.success("CSV를 등록하고 로컬 저장소에 가져왔습니다.")
                return True
            if revoke:
                revoke_csv(namespace)
                st.success("로컬 이용 확인을 철회했습니다.")
        except (OSError, ValueError, RuntimeError) as error:
            st.error(str(error))
    return False


def _reset_workspace() -> None:
    st.session_state.pop("dg_association_result", None)
    for key in list(st.session_state):
        if (
            key.startswith("dg_")
            and not key.startswith("dg_nav_")
            and key not in {"dg_source", "dg_remember"}
        ) or key.startswith(("d5_", "d6_")):
            st.session_state.pop(key, None)


def _get_workspace(dataset: Dataset, analysis: StoreAnalysis | None):
    cached = st.session_state.get("dg_catalog")
    if cached is not None and cached[0] is dataset:
        return cached[1:]
    fingerprint = (
        analysis.fingerprint
        if analysis
        else digest(
            [
                sorted(
                    (c.internal_id, c.char_name, c.work)
                    for c in dataset.characters.values()
                ),
                sorted(dataset.iter_mappings()),
                DEMO_V2_HASHES
                if any(
                    c.source_id == DEMO_V2_SOURCE for c in dataset.characters.values()
                )
                else None,
            ]
        )
    )
    state = st.session_state.get("dg_workspace")
    if state is None or state.fingerprint != fingerprint:
        if state is not None:
            _reset_workspace()
            st.session_state.pop("trope_a", None)
            st.session_state.pop("trope_b", None)
            reset_analysis_filters()
            reset_discovery()
            reset_evidence()
            for group in WORK_GROUPS:
                st.session_state.pop(group, None)
        state = Workspace(fingerprint)
    catalog = build_catalog(dataset)
    st.session_state["dg_workspace"] = state
    st.session_state["dg_catalog"] = (dataset, state, catalog)
    return state, catalog


def _render_dataset(
    dataset: Dataset,
    summary: DatasetSummary,
    analysis: StoreAnalysis | None,
    route: str,
) -> None:
    state, catalog = _get_workspace(dataset, analysis)
    if not dataset.characters:
        st.info("분석할 캐릭터가 없습니다.")
    sources = {character.source_id for character in dataset.characters.values()}
    if route != HOME:
        if DEMO_V2_SOURCE in sources:
            st.caption(DEMO_V2_NOTICE)
        elif DEMO_SOURCE in sources:
            st.caption(DEMO_NOTICE)
    render_link_back(state, route)
    if route not in {ANALYSIS, DISCOVERY}:
        render_navigation(
            route,
            dataset,
            state,
            catalog,
            partial(_render_dashboard, summary, catalog),
            analysis,
        )
    else:
        _render_analysis(dataset, analysis, route, state, catalog)
    if (
        state.transfer_target
        and available_route(state.transfer_target) != state.transfer_target
    ):
        state.clear_transfer()
    if state.transfer is not None:
        confirm_transfer(
            state,
            catalog,
            analysis.validate if analysis else dataset.require_current_permission,
            {key: trope_label(dataset, key) for key in catalog["trope"]},
            work_labels(dataset, dataset.work_titles),
        )


def _discard_edits(state: Workspace, route: str, prefix: str) -> None:
    state.edits.pop(route, None)
    state.pair_edits.pop(route, None)
    for name in ("medium", "works", "minimum"):
        st.session_state.pop(prefix + name, None)
    if route == ANALYSIS:
        for key in ("trope_a", "trope_b", "evidence_extra"):
            st.session_state.pop(key, None)
        st.session_state["evidence_extra"] = list(
            st.session_state.get(EXPANSION_APPLIED, ())
        )
    elif route == DISCOVERY:
        st.session_state.pop("dg_manual_tropes", None)


def _render_analysis(dataset, analysis, route, state, catalog) -> None:
    if route != ANALYSIS:
        st.caption(f"홈 / 분석 / {route}")
    st.header(route)
    applied = state.applied.get(
        route, Conditions(AnalysisFilters(min_cooccurrence=DEFAULT_CANDIDATE_MINIMUM))
    )
    prefix = f"dg_{route}_"
    if st.session_state.pop("dg_analysis_seed", False):
        state.edits.pop(route, None)
        state.pair_edits.pop(route, None)
        if route == ANALYSIS:
            state.analysis_widgets.clear()
        for name in ("medium", "works", "minimum"):
            st.session_state.pop(prefix + name, None)
        for name in ("trope_a", "trope_b"):
            st.session_state.pop(name, None)
        if route == ANALYSIS:
            reset_evidence()
            st.session_state["evidence_extra"] = list(applied.tropes[2:])
            st.session_state[EXPANSION_APPLIED] = applied.tropes[2:]
    incoming = state.incoming.pop(route, None)
    if incoming is not None:
        state.edits[route] = incoming
        for name in ("medium", "works", "minimum"):
            st.session_state.pop(prefix + name, None)
        st.session_state.pop("dg_manual_tropes", None)
        st.session_state["dg_discovery_mode"] = "수동 조합 탐색"
    if route == ANALYSIS:
        for key, value in state.analysis_widgets.items():
            if key not in st.session_state:
                st.session_state[key] = value
    mode = ""
    if route == DISCOVERY:
        st.session_state.setdefault("dg_discovery_mode", state.discovery_mode)
        mode = (
            st.segmented_control(
                "탐색 방식",
                ("수동 조합 탐색", "자동 유형 후보 탐색"),
                key="dg_discovery_mode",
                label_visibility="collapsed",
            )
            or "수동 조합 탐색"
        )
        state.discovery_mode = mode
    is_auto = route == DISCOVERY and mode == "자동 유형 후보 탐색"
    condition_key = route
    if is_auto:
        condition_key = "automatic_discovery"
        prefix = "dg_automatic_discovery_"
        applied = state.applied.get(condition_key, Conditions(applied.filters))
        st.caption("데이터에서 반복해서 함께 등장하는 트로프 조합을 찾습니다.")
    automatic = None
    with st.container(
        border=True,
        key="ta_conditions_association" if route == ANALYSIS else "ta_conditions",
    ):
        st.subheader("분석 조건")
        draft_tropes = applied.tropes
        if route == ANALYSIS:
            labels = {key: trope_label(dataset, key) for key in catalog["trope"]}
            options = sorted(labels, key=lambda key: (labels[key], key))
            selected = []
            for position, (column, (label, key)) in enumerate(
                zip(
                    st.columns(2),
                    ((TROPE_A, "trope_a"), (TROPE_B, "trope_b")),
                    strict=True,
                )
            ):
                previous = state.pair_edits.get(
                    route, (*applied.tropes[:2], None, None)
                )
                initial = previous[position]
                choice = column.selectbox(
                    label,
                    options,
                    index=options.index(initial) if initial in options else None,
                    key=key,
                    format_func=labels.__getitem__,
                    placeholder="항목을 선택하세요",
                )
                selected.append(choice)
            state.pair_edits[route] = tuple(selected)
            draft_tropes = tuple(choice for choice in selected if choice is not None)
        elif mode == "수동 조합 탐색":
            labels = {key: trope_label(dataset, key) for key in catalog["trope"]}
            saved_draft = state.edits.get(route, applied).tropes
            draft_tropes = tuple(
                st.multiselect(
                    "선택 트로프",
                    tuple(labels),
                    default=list(saved_draft),
                    format_func=labels.__getitem__,
                    key="dg_manual_tropes",
                    max_selections=max(10, len(saved_draft), len(applied.tropes)),
                    placeholder="항목을 선택하세요",
                )
            )
        defaults = state.edits.get(condition_key, applied).filters
        medium, works = render_scope_filters(dataset, prefix=prefix, defaults=defaults)
        expansion = st.container() if route == ANALYSIS else None
        details, reset_column, apply_column = st.columns(
            (5, 1, 1), vertical_alignment="top"
        )
        minimum = defaults.min_cooccurrence
        if not is_auto:
            with details:
                minimum = render_candidate_minimum(
                    prefix,
                    defaults.min_cooccurrence,
                    in_details=route == ANALYSIS or mode == "수동 조합 탐색",
                )
        reset_column.button(
            "범위 초기화" if is_auto else "초기화",
            on_click=reset_filter_draft,
            args=(prefix,),
            width="stretch",
        )
        draft = AnalysisFilters(
            medium=medium, work_keys=works, min_cooccurrence=minimum
        )
        state.edits[condition_key] = Conditions(draft, draft_tropes)
        apply_clicked = (
            False
            if is_auto
            else apply_column.button(
                "분석 실행",
                key=prefix + "apply",
                type="primary",
                width="stretch",
            )
        )
        if is_auto:
            automatic = render_automatic_controls()
            apply_clicked = automatic[-1]
        if apply_clicked:
            if route == ANALYSIS and draft_tropes != applied.tropes[:2]:
                evidence_open = st.session_state.get("evidence_open", False)
                extras = tuple(st.session_state.get("evidence_extra", ()))
                previous_extras = st.session_state.get(EXPANSION_APPLIED, ())
                reset_evidence()
                if extras != previous_extras:
                    extras = tuple(key for key in extras if key not in draft_tropes)
                    st.session_state["evidence_extra"] = list(extras)
                    st.session_state[EXPANSION_APPLIED] = extras
                st.session_state["evidence_open"] = evidence_open
            elif route == ANALYSIS:
                apply_expansion()
            applied = state.edits[condition_key]
            state.applied[condition_key] = applied
        if expansion is not None:
            with expansion:
                if retain_expansion_selection(set(options).difference(selected)):
                    st.info(TROPE_SELECTION_REMOVED)
                render_expansion_controls(dataset, options, tuple(selected))
    edited = state.edits[condition_key] != applied or (
        route == ANALYSIS
        and tuple(st.session_state.get("evidence_extra", ()))
        != st.session_state.get(EXPANSION_APPLIED, ())
    )
    if edited:
        notice, cancel = st.columns((5, 1), vertical_alignment="center")
        cancel.button(
            "조건 편집 취소",
            key=prefix + "discard",
            on_click=_discard_edits,
            args=(state, condition_key, prefix),
        )
        action = "빈발 조합 탐색" if is_auto else "분석 실행"
        notice.caption(
            f"편집 중인 조건이 있습니다. ‘{action}’을 누르면 결과와 목록에 반영됩니다."
        )
    filters = applied.filters
    scope = filters.scope(dataset)
    works = (
        "전체"
        if filters.work_keys is None
        else (
            ", ".join(catalog["work"][key].label for key in filters.work_keys)
            or "선택된 작품 없음"
        )
    )
    st.caption(
        f"현재 적용 조건 · 매체 {MEDIA[filters.medium]} · 작품 {works} · "
        f"분모 {len(dataset.characters) if scope is None else len(scope):,}명"
    )
    for group in WORK_GROUPS:
        valid = (
            dataset.work_titles
            if scope is None
            else {
                key
                for key, ids in dataset.work_key_to_characters.items()
                if scope & ids
            }
        )
        retain_work_selection(group, valid, persist=True)

    def open_character(key):
        open_detail(state, catalog["character"][key])

    with st.container(border=route != DISCOVERY, key="ta_results"):
        if route == DISCOVERY:
            render_discovery(
                dataset,
                filters,
                scope,
                analysis=analysis,
                workspace=state,
                mode=mode,
                selected=applied.tropes,
                automatic=automatic,
                open_character=open_character,
            )
        else:
            complete_selection = _render_association(
                dataset,
                filters,
                scope,
                analysis,
                selected=applied.tropes,
                open_character=open_character,
                draft_pair=state.pair_edits.get(route, ()),
            )
            state.analysis_widgets = {
                key: st.session_state[key]
                for key in (
                    "evidence_extra",
                    EXPANSION_APPLIED,
                    "comparison_open",
                    *WORK_GROUPS,
                )
                if key in st.session_state
            }
            st.button(
                "유형 발견으로 조건 전달",
                disabled=not complete_selection
                and filters.medium is None
                and filters.work_keys is None,
                on_click=_transfer_conditions,
                args=(state, Conditions(filters, complete_selection or ()), edited),
            )
            for target, label in (
                (MAP, "분포도로 조건 전달"),
                (ERAS, "시대별 탐색으로 조건 전달"),
            ):
                if available_route(target) != target:
                    continue
                st.button(
                    label,
                    key=f"dg_association_send_{target}",
                    disabled=not complete_selection,
                    on_click=_transfer_conditions,
                    args=(
                        state,
                        Conditions(filters, complete_selection or ()),
                        edited,
                        target,
                    ),
                )


def _transfer_conditions(
    state: Workspace, applied: Conditions, edited: bool, target: str = DISCOVERY
) -> None:
    state.transfer = applied
    state.transfer_target = target
    state.transfer_has_edits = edited


def _render_dashboard(
    summary: DatasetSummary, catalog: dict, *, compact: bool = False
) -> None:
    if not compact:
        st.header("데이터 현황")
    report = summary.report
    metrics = (
        ("전체 캐릭터 ID", report.character_count),
        ("고유 작품", len(catalog["work"])),
        ("고유 트로프", len(catalog["trope"])),
        ("고유 매핑", report.mapping_count),
    )
    with st.container(key="ta_metrics"):
        for column, (label, count) in zip(
            st.columns(len(metrics)), metrics, strict=True
        ):
            column.metric(label, f"{count:,}")
    st.caption(f"원본 행 {report.raw_rows:,}개 · 중복 제거 {report.duplicate_rows:,}개")
    if summary.by_medium:
        with st.expander("매체별 집계"):
            rows = [
                {
                    "매체": MEDIA[row.medium],
                    "원본 행": row.raw_rows,
                    "캐릭터": row.character_count,
                    "작품": row.work_count,
                    "트로프": row.trope_count,
                    "고유 매핑": row.mapping_count,
                }
                for row in summary.by_medium
            ]
            st.dataframe(rows, hide_index=True)
            if report.character_count:
                st.subheader("매체별 캐릭터 분포")
                chart_rows = [
                    {**row, "색상": MEDIA_COLORS[medium.medium]}
                    for row, medium in zip(rows, summary.by_medium, strict=True)
                ]
                st.bar_chart(chart_rows, x="매체", y="캐릭터", color="색상")


def _render_association(
    dataset: Dataset,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    analysis: StoreAnalysis | None = None,
    *,
    selected: tuple[str, ...] = (),
    draft_pair: tuple[str | None, ...] = (),
    open_character=None,
) -> tuple[str, ...] | None:
    count = len(dataset.characters) if scope is None else len(scope)
    if not count:
        st.info("현재 분석 범위에 해당하는 캐릭터가 없습니다.")
        return
    valid = dataset.trope_id_to_characters
    tropes = sorted(valid, key=lambda key: (dataset.trope_display_label(key), key))
    if len(tropes) < 2:
        st.info("분석하려면 서로 다른 트로프가 두 개 이상 필요합니다.")
        return
    if len(selected) < 2:
        st.info("서로 다른 두 트로프를 고르고 조건을 적용하세요.")
        return
    trope_a, trope_b = selected[:2]
    if trope_a == trope_b:
        reset_evidence(keep_expansion=True)
        st.info("서로 다른 두 트로프를 선택하세요.")
        return

    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    cached = st.session_state.get("dg_association_result")
    context = (
        trope_a,
        trope_b,
        filters.medium,
        filters.works,
        filters.work_keys,
        analysis.fingerprint if analysis else None,
    )
    if cached is not None and cached[0] is dataset and cached[1] == context:
        result = cached[2]
    else:
        result = (
            analysis.association(trope_a, trope_b, filters=filters)
            if analysis
            else analyze_association(dataset, trope_a, trope_b, scope=scope)
        )
        st.session_state["dg_association_result"] = (dataset, context, result)
    # Reserve the result area above the pair metrics while reusing the expansion count.
    summary = st.container()
    evidence = st.container()
    st.subheader("두 트로프의 연관성")
    st.text(f"{trope_label(dataset, trope_a)} + {trope_label(dataset, trope_b)}")
    with st.container(key="ta_core_metrics"):
        first, second = st.columns(2)
        with first, st.container(key="ta_metric_core_1", border=True):
            st.metric(LIFT, _format_metric(result.lift))
            st.caption("1은 두 트로프가 독립일 때의 기대 수준입니다.")
            st.caption(ASSOCIATION_GUIDANCE)
            swatches = " · ".join(
                f'<span style="color:{color}">●</span> {label}'
                for color, label in zip(
                    LIFT_COLORS.values(), ("1 미만", "1", "1 초과"), strict=True
                )
            )
            st.html(f'<div style="font-size:13px">{swatches}</div>')
        with second, st.container(key="ta_metric_core_2", border=True):
            for column, (direction, value) in zip(
                st.columns(2),
                (
                    ("A → B", result.confidence_a_to_b),
                    ("B → A", result.confidence_b_to_a),
                ),
                strict=True,
            ):
                column.metric(
                    f"{CONFIDENCE} ({direction})",
                    _format_metric(value, percentage=True),
                )
            st.caption("화살표 왼쪽 트로프가 등장한 캐릭터를 각각 분모로 사용합니다.")
    with st.container(key="ta_metric_support", border=True):
        st.subheader("등장 통계 및 계산 근거")
        for column, (label, value) in zip(
            st.columns(3),
            (
                ("동시 등장 수", f"{result.cooccurrence_count:,}"),
                (EXPECTED, _format_metric(result.expected)),
                (SUPPORT, _format_metric(result.support, percentage=True)),
            ),
            strict=True,
        ):
            column.metric(label, value)
        st.caption(
            f"분석 범위 캐릭터 수 {result.character_count:,}명 · "
            f"트로프 A 빈도 {result.count_a:,}명 · 트로프 B 빈도 {result.count_b:,}명"
        )
        with st.expander("수식 및 해석"):
            st.write("기대 등장 수 = A 빈도 × B 빈도 ÷ 분석 범위 캐릭터 수")
            st.write("등장 비율 = 동시 등장 수 ÷ 분석 범위 캐릭터 수")
            st.write("연관성(lift) = 동시 등장 수 ÷ 기대 등장 수")
            st.write("조건부 등장 비율 = 동시 등장 수 ÷ 출발 트로프 빈도")
    selected = render_expansion(
        dataset,
        (trope_a, trope_b),
        tropes,
        filters,
        scope,
        analysis=analysis,
        excluded=tuple(key for key in draft_pair if key is not None),
        summary=summary,
        base_count=result.cooccurrence_count,
    )
    with evidence:
        render_evidence(
            dataset,
            selected,
            filters,
            scope,
            open_character=open_character,
            validate=validate,
        )
    render_comparison(dataset, trope_a, trope_b, filters, scope, validate=validate)
    return selected


def _format_metric(value: float | None, *, percentage: bool = False) -> str:
    if value is None:
        return "정의되지 않음"
    return f"{value:.2%}" if percentage else f"{value:,.3g}"
