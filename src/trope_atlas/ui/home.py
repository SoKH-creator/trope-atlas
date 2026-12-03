from pathlib import Path

import streamlit as st

from trope_atlas.analysis import (
    AnalysisFilters,
    DatasetSummary,
    analyze_association,
    summarize_dataset,
)
from trope_atlas.data import DataLoadError, Dataset, load_aloha_zip, load_csv, load_csvs
from trope_atlas.ui.analysis_filters import (
    render_analysis_filters,
    reset_analysis_filters,
)
from trope_atlas.ui.comparison import render_comparison
from trope_atlas.ui.discovery import render_discovery, reset_discovery
from trope_atlas.ui.explorer import (
    render_evidence,
    render_expansion,
    render_explorer,
    reset_evidence,
    reset_expansion,
    reset_explorer,
)

_ROOT = Path(__file__).resolve().parents[3]


def _load_dataset(source: str) -> Dataset:
    if source == "합성 예제":
        return load_csv(_ROOT / "examples" / "characters.csv")
    if source == "매체 비교 합성 예제":
        examples = _ROOT / "examples"
        return load_csvs(
            (examples / "demo_animated.csv", examples / "demo_live.csv"),
            media=("animated", "live"),
        )
    raw = _ROOT / "data" / "raw"
    archive = raw / "raw_data.zip"
    if archive.exists():
        return load_aloha_zip(archive)
    csv_paths = [
        path
        for name in ("char_features_animated.csv", "char_features_live.csv")
        if (path := raw / name).is_file()
    ]
    if csv_paths:
        return load_csvs(csv_paths)
    raise DataLoadError("data/raw/에서 ALOHA 파일을 찾을 수 없습니다.")


def render_home() -> None:
    st.set_page_config(page_title="Trope Atlas")
    st.title("Trope Atlas")
    st.write("캐릭터와 트로프의 관계를 탐색하는 로컬 분석 도구입니다.")
    source = st.radio("데이터 원본", ("합성 예제", "매체 비교 합성 예제", "로컬 ALOHA"))
    if source == "로컬 ALOHA":
        st.caption("data/raw/에 raw_data.zip 또는 ALOHA 캐릭터 CSV를 두세요.")
    reload_requested = st.button("데이터 확인")
    if reload_requested or st.session_state.get("data_source") != source:
        st.session_state.pop("dataset", None)
        st.session_state.pop("dataset_summary", None)
        st.session_state.pop("data_load_error", None)
        st.session_state.pop("trope_a", None)
        st.session_state.pop("trope_b", None)
        reset_analysis_filters()
        reset_discovery()
        reset_evidence()
        reset_explorer()
        st.session_state["data_source"] = source
    if reload_requested:
        try:
            dataset = _load_dataset(source)
        except (DataLoadError, OSError) as error:
            st.session_state["data_load_error"] = f"데이터 로딩 실패 — {error}"
        else:
            st.session_state["dataset_summary"] = summarize_dataset(dataset)
            st.session_state["dataset"] = dataset
    if error_message := st.session_state.get("data_load_error"):
        st.error(error_message)
        return
    dataset = st.session_state.get("dataset")
    if dataset is None:
        st.info("데이터 원본을 고르고 데이터 확인을 누르세요.")
        return

    _render_dashboard(st.session_state["dataset_summary"])
    filters = render_analysis_filters(dataset)
    scope = filters.scope(dataset)
    _render_association(dataset, filters, scope)
    render_discovery(dataset, filters, scope)
    render_explorer(dataset)


def _render_dashboard(summary: DatasetSummary) -> None:
    st.header("데이터셋 대시보드")
    report = summary.report
    metrics = (
        ("전체 캐릭터 ID", report.character_count),
        ("고유 작품", report.work_count),
        ("고유 트로프", report.trope_count),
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
    dataset: Dataset, filters: AnalysisFilters, scope: frozenset[str] | None
) -> None:
    st.header("트로프 연관성")
    count = len(dataset.characters) if scope is None else len(scope)
    st.caption(f"현재 분석 범위 캐릭터 수 {count:,}명")
    if not dataset.characters:
        st.info("분석할 캐릭터가 없습니다.")
        return
    if count == 0:
        st.info("현재 분석 범위에 해당하는 캐릭터가 없습니다.")
    tropes = sorted(dataset.trope_to_characters)
    if len(tropes) < 2:
        st.info("분석하려면 서로 다른 트로프가 두 개 이상 필요합니다.")
        return

    trope_a = st.selectbox(
        "트로프 A", tropes, index=None, key="trope_a", on_change=reset_expansion
    )
    trope_b = st.selectbox(
        "트로프 B", tropes, index=None, key="trope_b", on_change=reset_expansion
    )
    if trope_a is None or trope_b is None:
        reset_evidence()
        return
    if trope_a == trope_b:
        reset_evidence()
        st.info("서로 다른 두 트로프를 선택하세요.")
        return

    result = analyze_association(dataset, trope_a, trope_b, scope=scope)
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
    selected = render_expansion(dataset, (trope_a, trope_b), tropes, filters, scope)
    render_evidence(dataset, selected, filters, scope)


def _format_metric(value: float | None, *, percentage: bool = False) -> str:
    if value is None:
        return "정의되지 않음"
    return f"{value:.2%}" if percentage else f"{value:,.3g}"
