import streamlit as st

from trope_atlas.analysis import (
    AnalysisFilters,
    DatasetSummary,
    analyze_association,
    summarize_dataset,
)
from trope_atlas.analysis.cache import SnapshotChanged
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import (
    DataLoadError,
    Dataset,
    SQLiteStore,
    load_csv,
    load_csvs,
    resolve_data_dir,
)
from trope_atlas.data.demo import (
    DEMO_FILES,
    DEMO_MEDIA,
    DEMO_SOURCE,
    fictional_metadata,
)
from trope_atlas.data.local_confirmation import register_csv, revoke_csv
from trope_atlas.data.paths import REPO_ROOT
from trope_atlas.ui.analysis_filters import (
    render_analysis_filters,
    reset_analysis_filters,
    retain_work_selection,
)
from trope_atlas.ui.comparison import WORK_GROUPS, render_comparison
from trope_atlas.ui.discovery import render_discovery, reset_discovery
from trope_atlas.ui.explorer import (
    render_evidence,
    render_expansion,
    render_explorer,
    reset_evidence,
    reset_expansion,
    reset_explorer,
    retain_expansion_selection,
)
from trope_atlas.ui.resources import TROPE_A, TROPE_B, TROPE_SELECTION_REMOVED

_ROOT = REPO_ROOT
_DATASET = "d1_synthetic_dataset"
_SUMMARY = "d1_synthetic_summary"
_STORE_SOURCE = "로컬 SQLite"
_DEMO_SOURCE = "소금유리 연대기 시연"
_DEMO_NOTICE = "가상 시연 데이터 · 작품, 명칭, 연도와 분석 결과는 모두 창작 예시입니다."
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
    st.set_page_config(page_title="Trope Atlas")
    st.title("Trope Atlas")
    st.write("캐릭터와 트로프의 관계를 탐색하는 로컬 분석 도구입니다.")
    source = st.radio("데이터 원본", (*_SYNTHETIC_SOURCES, _STORE_SOURCE, "로컬 ALOHA"))
    try:
        st.caption(f"데이터 루트 · {resolve_data_dir()}")
    except (RuntimeError, ValueError):
        st.warning("TROPE_ATLAS_DATA_DIR에 절대 로컬 경로를 지정하세요.")
    allowed = source in (*_SYNTHETIC_SOURCES, _STORE_SOURCE)
    if not allowed:
        st.info(_BLOCKED)
        st.link_button(
            "ALOHA 연구진 배포 페이지", "https://cs.uwaterloo.ca/~jhoey/research/aloha/"
        )
    if source == _DEMO_SOURCE:
        st.caption(_DEMO_NOTICE)
    reload_requested = st.button("데이터 확인", disabled=not allowed)
    if source == _STORE_SOURCE:
        reload_requested = _local_csv_controls() or reload_requested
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
        reset_explorer()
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
                reset_discovery()
                reset_evidence(keep_expansion=True)
                analysis = StoreAnalysis.load(analysis.cache.store)
                dataset = analysis.dataset
                summary = analysis.summary()
                st.session_state[_DATASET] = dataset
                st.session_state[_SUMMARY] = summary
                st.session_state["_d1_session_receipt"] = (dataset, summary, analysis)
        with display.container():
            _render_dataset(dataset, summary, analysis)
            if analysis:
                analysis.validate()
    except (OSError, DataLoadError, RuntimeError) as error:
        display.empty()
        st.session_state.pop(_DATASET, None)
        st.session_state.pop(_SUMMARY, None)
        st.session_state.pop("_d1_session_receipt", None)
        reset_discovery()
        reset_evidence()
        reset_explorer()
        st.error(f"데이터 로딩 실패 — {error}")


def _local_csv_controls() -> bool:
    with st.expander("내 CSV 등록 또는 철회"):
        with st.form("local_csv_confirmation"):
            path = st.text_input("CSV 절대 경로")
            namespace = st.text_input("출처 식별자", placeholder="user:my-data")
            medium = st.selectbox("CSV 매체", ("unknown", "animated", "live"))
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


def _render_dataset(
    dataset: Dataset, summary: DatasetSummary, analysis: StoreAnalysis | None
) -> None:
    source_ids = {character.source_id for character in dataset.characters.values()}
    if DEMO_SOURCE in source_ids:
        st.caption(
            _DEMO_NOTICE
            if source_ids == {DEMO_SOURCE}
            else "이 결과에는 창작 시연 자료가 포함되어 있습니다."
        )
        with st.expander("시연 작품의 가상 제목과 공개 연도"):
            st.dataframe(fictional_metadata()["works"], hide_index=True)
    _render_dashboard(summary)
    filters = render_analysis_filters(dataset)
    scope = filters.scope(dataset)
    valid_works = (
        dataset.work_titles
        if scope is None
        else {key for key, ids in dataset.work_key_to_characters.items() if scope & ids}
    )
    for group in WORK_GROUPS:
        retain_work_selection(group, valid_works, persist=True)
    _render_association(dataset, filters, scope, analysis)
    render_discovery(dataset, filters, scope, analysis=analysis)
    render_explorer(dataset, analysis.cache.store.metadata if analysis else None)


def _render_dashboard(summary: DatasetSummary) -> None:
    st.header("데이터셋 대시보드")
    report = summary.report
    metrics = (
        ("전체 캐릭터 ID", report.character_count),
        ("고유 작품", summary.work_count),
        ("고유 트로프", summary.trope_count),
        ("고유 매핑", report.mapping_count),
    )
    for column, (label, count) in zip(st.columns(len(metrics)), metrics, strict=True):
        column.metric(label, f"{count:,}")
    st.caption(f"원본 행 {report.raw_rows:,}개 · 중복 제거 {report.duplicate_rows:,}개")
    if summary.by_medium:
        rows = [
            {
                "매체": row.medium,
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
            st.bar_chart(rows, x="매체", y="캐릭터")


def _render_association(
    dataset: Dataset,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    analysis: StoreAnalysis | None = None,
) -> None:
    st.header("트로프 연관성")
    count = len(dataset.characters) if scope is None else len(scope)
    st.caption(f"현재 분석 범위 캐릭터 수 {count:,}명")
    valid = dataset.trope_id_to_characters
    removed = False
    for key in ("trope_a", "trope_b"):
        if (
            previous := st.session_state.get(key)
        ) is not None and previous not in valid:
            st.session_state.pop(key, None)
            removed = True
    removed = retain_expansion_selection(valid) or removed
    if removed:
        st.info(TROPE_SELECTION_REMOVED)
    if not dataset.characters:
        st.info("분석할 캐릭터가 없습니다.")
        return
    if count == 0:
        st.info("현재 분석 범위에 해당하는 캐릭터가 없습니다.")
    tropes = sorted(valid, key=lambda key: (dataset.trope_display_label(key), key))
    if len(tropes) < 2:
        st.info("분석하려면 서로 다른 트로프가 두 개 이상 필요합니다.")
        return

    trope_a = st.selectbox(
        TROPE_A,
        tropes,
        index=None,
        key="trope_a",
        on_change=reset_expansion,
        format_func=dataset.trope_display_label,
    )
    trope_b = st.selectbox(
        TROPE_B,
        tropes,
        index=None,
        key="trope_b",
        on_change=reset_expansion,
        format_func=dataset.trope_display_label,
    )
    if trope_a is None or trope_b is None:
        reset_evidence()
        return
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
        "A·B 통계 · Support와 기대 횟수는 현재 분석 범위의 캐릭터 수를 기준으로 계산합니다."
    )
    metrics = (
        ("분석 범위 캐릭터 수", f"{result.character_count:,}"),
        ("트로프 A 빈도", f"{result.count_a:,}"),
        ("트로프 B 빈도", f"{result.count_b:,}"),
        ("동시 등장 수", f"{result.cooccurrence_count:,}"),
        ("기대 동시 등장 횟수", _format_metric(result.expected)),
        ("Support", _format_metric(result.support, percentage=True)),
        ("Lift", _format_metric(result.lift)),
        (
            "Confidence (A → B)",
            _format_metric(result.confidence_a_to_b, percentage=True),
        ),
        (
            "Confidence (B → A)",
            _format_metric(result.confidence_b_to_a, percentage=True),
        ),
    )
    columns = st.columns(3)
    for index, (label, value) in enumerate(metrics):
        columns[index % len(columns)].metric(label, value)

    st.caption(
        "Confidence는 출발 트로프를 가진 캐릭터 중 두 트로프를 모두 가진 비율입니다. "
        "Lift는 독립일 때의 기대 횟수 대비 관측 횟수입니다. "
        "1보다 크면 기대보다 자주, 1보다 작으면 기대보다 드물게 동시 등장합니다. "
        "Lift만으로 인과관계나 통계적 유의성을 판단할 수 없습니다."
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
