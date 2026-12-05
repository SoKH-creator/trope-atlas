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
)
from trope_atlas.data.local_confirmation import register_csv, revoke_csv
from trope_atlas.data.paths import REPO_ROOT
from trope_atlas.ui.analysis_filters import (
    render_analysis_filters,
    reset_analysis_filters,
    retain_work_selection,
    work_labels,
)
from trope_atlas.ui.catalog import build_catalog
from trope_atlas.ui.comparison import WORK_GROUPS, render_comparison
from trope_atlas.ui.discovery import render_discovery, reset_discovery
from trope_atlas.ui.explorer import (
    EXPANSION_APPLIED,
    render_evidence,
    render_expansion,
    reset_evidence,
    retain_expansion_selection,
)
from trope_atlas.ui.labels import trope_label
from trope_atlas.ui.portal import (
    ANALYSIS,
    DISCOVERY,
    HOME,
    MANAGEMENT,
    confirm_transfer,
    render_menu,
    render_navigation,
)
from trope_atlas.ui.resources import (
    CONFIDENCE,
    DEMO_NOTICE,
    EXPECTED,
    LIFT,
    MEDIA,
    SUPPORT,
    TROPE_A,
    TROPE_B,
    TROPE_SELECTION_REMOVED,
)
from trope_atlas.ui.start_settings import load_start_choice, save_start_choice
from trope_atlas.ui.theme import MEDIA_COLORS, render_styles
from trope_atlas.ui.workspace import Conditions, Workspace

_ROOT = REPO_ROOT
_DATASET = "d1_synthetic_dataset"
_SUMMARY = "d1_synthetic_summary"
_STORE_SOURCE = "로컬 SQLite"
_DEMO_SOURCE = "소금유리 연대기 시연"
_SYNTHETIC_SOURCES = (_DEMO_SOURCE, "합성 예제", "매체 비교 합성 예제")
_BLOCKED = "SOURCE_PERMISSION_BLOCKED: 권한이 확인된 합성 예제를 선택하세요."


def _load_dataset(source: str) -> Dataset:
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
    render_styles()
    if not active:
        st.title("Trope Atlas")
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
        source_options = (*sources, "로컬 ALOHA")
        current_source = st.session_state.get("data_source", _DEMO_SOURCE)
        source = st.radio(
            "데이터 원본",
            source_options,
            index=source_options.index(current_source),
            key="dg_source",
        )
        if not active and saved and st.button("준비된 데이터로 시작"):
            source, reuse = saved, True
        if not active and saved:
            st.caption(
                "다른 데이터로 시작하려면 아래에서 데이터를 선택하고 확인하세요."
            )
    else:
        source = st.session_state["data_source"]
    allowed = source in sources
    if not allowed:
        st.info(_BLOCKED)
        st.link_button(
            "ALOHA 연구진 배포 페이지", "https://cs.uwaterloo.ca/~jhoey/research/aloha/"
        )
    if show_controls and source == _DEMO_SOURCE:
        st.caption(DEMO_NOTICE)
    reload_requested = reuse
    if show_controls:
        reload_requested = (
            st.button("데이터 확인", disabled=not allowed, key="dg_load") or reuse
        )
        remember = st.checkbox("다음 시작에 이 선택 저장", key="dg_remember")
    if show_controls and source == _STORE_SOURCE:
        reload_requested = _local_csv_controls() or reload_requested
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
                route = st.session_state.get("dg_return_route", HOME)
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
    for key in list(st.session_state):
        if (
            key.startswith("dg_")
            and not key.startswith("dg_nav_")
            and key not in {"dg_source", "dg_remember"}
        ):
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
    if any(
        character.source_id == DEMO_SOURCE for character in dataset.characters.values()
    ):
        st.caption(DEMO_NOTICE)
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
        for key in ("trope_a", "trope_b"):
            st.session_state.pop(key, None)


def _render_analysis(dataset, analysis, route, state, catalog) -> None:
    st.caption(f"홈 / 분석 / {route}")
    st.header(route)
    applied = state.applied.get(route, Conditions())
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
    if route == ANALYSIS:
        for key, value in state.analysis_widgets.items():
            if key not in st.session_state:
                st.session_state[key] = value
    focus = st.toggle("집중 모드", key=prefix + "focus")
    with (
        st.container(border=True, key="ta_conditions"),
        st.expander(
            "분석 조건 및 세부 설정", expanded=not focus and not bool(applied.tropes)
        ),
    ):
        draft = render_analysis_filters(
            dataset, prefix=prefix, defaults=state.edits.get(route, applied).filters
        )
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
                )
                selected.append(choice)
            state.pair_edits[route] = tuple(selected)
            draft_tropes = tuple(choice for choice in selected if choice is not None)
            if draft_tropes == applied.tropes[:2]:
                draft_tropes = applied.tropes
        state.edits[route] = Conditions(draft, draft_tropes)
        if st.button("조건 적용", key=prefix + "apply"):
            if draft_tropes != applied.tropes:
                evidence_open = st.session_state.get("evidence_open", False)
                reset_evidence()
                st.session_state["evidence_open"] = evidence_open
            applied = state.edits[route]
            state.applied[route] = applied
        if state.edits[route] != applied:
            st.button(
                "조건 편집 취소",
                key=prefix + "discard",
                on_click=_discard_edits,
                args=(state, route, prefix),
            )
            st.info(
                "편집 중인 조건이 있습니다. 아래 결과에는 마지막으로 적용한 조건이 표시됩니다."
            )
    filters = applied.filters
    scope = filters.scope(dataset)
    works = ", ".join(catalog["work"][key].label for key in filters.work_keys or ())
    st.caption(
        f"현재 적용 조건 · 매체 {MEDIA[filters.medium]} · 작품 {works or '전체'} · "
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
    center, side = (st.container(), None) if focus else st.columns((3, 1))
    inspector = None
    if side is not None:
        with side.container(border=True, key="ta_inspector"):
            inspector = st.expander("선택 정보", expanded=True)
        with inspector:
            if applied.tropes:
                for key in applied.tropes:
                    st.write(trope_label(dataset, key))
            elif route == ANALYSIS:
                st.caption("적용한 조합 없음")
            st.caption(f"최소 동시 등장 수 {filters.min_cooccurrence:,}건")
    with center, st.container(border=True, key="ta_results"):
        if route == DISCOVERY:
            render_discovery(
                dataset,
                filters,
                scope,
                analysis=analysis,
                workspace=state,
                inspector=inspector,
            )
        else:
            _render_association(
                dataset, filters, scope, analysis, selected=applied.tropes
            )
            state.analysis_widgets = {
                key: st.session_state[key]
                for key in (
                    "evidence_extra",
                    EXPANSION_APPLIED,
                    "expansion_sort",
                    "comparison_open",
                    *WORK_GROUPS,
                )
                if key in st.session_state
            }
            st.button(
                "유형 발견으로 범위 보내기",
                on_click=_transfer_to_discovery,
                args=(state, applied),
            )


def _transfer_to_discovery(state: Workspace, applied: Conditions) -> None:
    state.transfer = applied.transfer(medium=True, works=True, tropes=False)
    state.transfer_target = DISCOVERY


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
) -> None:
    count = len(dataset.characters) if scope is None else len(scope)
    if not count:
        st.info("현재 분석 범위에 해당하는 캐릭터가 없습니다.")
        return
    valid = dataset.trope_id_to_characters
    if retain_expansion_selection(valid):
        st.info(TROPE_SELECTION_REMOVED)
    tropes = sorted(valid, key=lambda key: (dataset.trope_display_label(key), key))
    if len(tropes) < 2:
        st.info("분석하려면 서로 다른 트로프가 두 개 이상 필요합니다.")
        return
    if len(selected) < 2:
        st.info("서로 다른 두 트로프를 고르고 조건을 적용하세요.")
        return
    trope_a, trope_b = selected[:2]
    st.caption(
        f"적용한 조합 · {trope_label(dataset, trope_a)} + {trope_label(dataset, trope_b)}"
    )
    if trope_a == trope_b:
        reset_evidence()
        st.info("서로 다른 두 트로프를 선택하세요.")
        return

    result = (
        analysis.association(trope_a, trope_b, filters=filters)
        if analysis
        else analyze_association(dataset, trope_a, trope_b, scope=scope)
    )
    if not filters.meets_minimum(result.cooccurrence_count):
        st.info(
            f"이 조합은 최소 동시 등장 수 {filters.min_cooccurrence:,}건 미만입니다."
        )
    st.caption(
        "등장 비율과 기대 등장 수는 현재 분석 범위의 캐릭터 수를 기준으로 계산합니다."
    )
    metrics = (
        ("분석 범위 캐릭터 수", f"{result.character_count:,}"),
        ("트로프 A 빈도", f"{result.count_a:,}"),
        ("트로프 B 빈도", f"{result.count_b:,}"),
        ("동시 등장 수", f"{result.cooccurrence_count:,}"),
        (EXPECTED, _format_metric(result.expected)),
        (SUPPORT, _format_metric(result.support, percentage=True)),
        (LIFT, _format_metric(result.lift)),
        (
            f"{CONFIDENCE} (A → B)",
            _format_metric(result.confidence_a_to_b, percentage=True),
        ),
        (
            f"{CONFIDENCE} (B → A)",
            _format_metric(result.confidence_b_to_a, percentage=True),
        ),
    )
    columns = st.columns(3)
    for index, (label, value) in enumerate(metrics):
        columns[index % len(columns)].metric(label, value)

    st.caption(
        "조건부 등장 비율(Confidence)은 출발 트로프를 가진 캐릭터 중 두 트로프를 모두 가진 비율입니다. "
        "연관성(lift)은 독립일 때의 기대 횟수 대비 관측 횟수입니다. "
        "1보다 크면 기대보다 자주, 1보다 작으면 기대보다 드물게 동시 등장합니다. "
        "인과관계와 통계적 유의성은 별도의 검정이 필요합니다."
    )
    render_comparison(dataset, trope_a, trope_b, filters, scope)
    selected = render_expansion(
        dataset, (trope_a, trope_b), tropes, filters, scope, analysis=analysis
    )
    render_evidence(dataset, selected, filters, scope)


def _format_metric(value: float | None, *, percentage: bool = False) -> str:
    if value is None:
        return "정의되지 않음"
    return f"{value:.2%}" if percentage else f"{value:,.3g}"
