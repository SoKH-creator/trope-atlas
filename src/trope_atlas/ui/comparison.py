import streamlit as st

from trope_atlas.analysis.comparison import summarize_scope, work_scope
from trope_atlas.analysis.filters import AnalysisFilters
from trope_atlas.data import Dataset
from trope_atlas.ui.analysis_filters import work_labels
from trope_atlas.ui.explorer import validate_panel
from trope_atlas.ui.labels import work_label
from trope_atlas.ui.resources import CONFIDENCE, EXPECTED, LIFT, MEDIA, SUPPORT
from trope_atlas.ui.result_table import ordered_rows, render_sort_headers

WORK_GROUPS = ("작품 집합 1", "작품 집합 2")


@st.fragment
def render_comparison(
    dataset: Dataset,
    a: str,
    b: str,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    validate=None,
) -> None:
    validate_panel(validate)
    if not st.checkbox("매체·작품 집합 비교", key="comparison_open"):
        return
    st.caption(
        "현재 분석 필터 안에서 비교합니다. N은 각 범위의 고유 캐릭터 ID 수이며, 두 작품 집합은 겹칠 수 있습니다. 빈 선택은 N=0입니다."
    )
    ids = frozenset(dataset.characters) if scope is None else scope
    labels = work_labels(
        dataset,
        (
            key
            for key, members in dataset.work_key_to_characters.items()
            if ids & members
        ),
    )
    scopes = {
        "애니메이션": ids & dataset.scope(media=("animated",)),
        "실사": ids & dataset.scope(media=("live",)),
    }
    for label in WORK_GROUPS:
        selection = st.multiselect(
            label,
            tuple(labels),
            format_func=labels.__getitem__,
            key=label,
            placeholder="항목을 선택하세요",
        )
        scopes[label] = ids & work_scope(dataset, selection)
    context = (a, b, filters, tuple(scopes.items()))
    cache = st.session_state.get("dg_comparison_result")
    if cache is None or cache[0] is not dataset or cache[1] != context:
        rows, details = _comparison_rows(dataset, a, b, filters, scopes)
        cache = st.session_state["dg_comparison_result"] = (
            dataset,
            context,
            rows,
            details,
        )
    _, _, rows, details = cache
    st.caption(
        "최다 작품 비중은 가장 많은 해당 캐릭터가 속한 작품의 수치 / n(A,B)입니다. 등장 비율·조건부 등장 비율·최다 작품 비중은 0–1입니다. 연관성(lift)은 1을 넘을 수 있습니다. 빈 지표는 분모가 0이라 정의되지 않습니다."
    )
    _render_comparison_table(rows, "comparison_summary")
    if details:
        _render_comparison_table(details, "comparison_works")
    else:
        st.info("비교 범위에서 두 트로프를 함께 가진 캐릭터가 없습니다.")
    validate_panel(validate)


def _comparison_rows(dataset, a, b, filters, scopes):
    rows = []
    details = []
    for label, group in scopes.items():
        summary = summarize_scope(dataset, a, b, group)
        r = summary.association
        rows.append(
            (
                label,
                {
                    "범위": label,
                    "N": r.character_count,
                    "n(A)": r.count_a,
                    "n(B)": r.count_b,
                    "n(A,B)": r.cooccurrence_count,
                    SUPPORT: r.support,
                    EXPECTED: r.expected,
                    LIFT: r.lift,
                    f"{CONFIDENCE} A → B": r.confidence_a_to_b,
                    f"{CONFIDENCE} B → A": r.confidence_b_to_a,
                    "해당 작품 수": len(summary.evidence_by_work),
                    "최다 작품 비중": summary.top_share,
                    "최소 동시 등장 충족": filters.meets_minimum(r.cooccurrence_count),
                },
            )
        )
        for key, count in summary.evidence_by_work_key:
            details.append(
                (
                    (label, key),
                    {
                        "범위": label,
                        "매체": MEDIA[key.medium],
                        "작품": work_label(dataset, key),
                        "해당 캐릭터 수": count,
                    },
                )
            )
    return rows, details


def _render_comparison_table(rows, name):
    sorts = st.session_state.setdefault("dg_comparison_sorts", {})
    pages = st.session_state.setdefault("dg_comparison_pages", {})
    columns = tuple(
        (
            title,
            lambda row, title=title: row[1][title],
            title not in ("범위", "매체", "작품"),
        )
        for title in rows[0][1]
        if title != "최소 동시 등장 충족"
    )
    render_sort_headers(columns, sorts, pages, name)
    ordered = ordered_rows(rows, columns, lambda row: row[0], sorts.get(name))
    st.table([row for _, row in ordered])
