import streamlit as st

from trope_atlas.analysis.comparison import summarize_scope, work_scope
from trope_atlas.analysis.filters import AnalysisFilters
from trope_atlas.data import Dataset
from trope_atlas.ui.analysis_filters import work_labels

WORK_GROUPS = ("작품 집합 1", "작품 집합 2")


def render_comparison(
    dataset: Dataset,
    a: str,
    b: str,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
) -> None:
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
            label, tuple(labels), format_func=labels.__getitem__, key=label
        )
        scopes[label] = ids & work_scope(dataset, selection)
    rows = []
    details = []
    for label, group in scopes.items():
        summary = summarize_scope(dataset, a, b, group)
        r = summary.association
        rows.append(
            {
                "범위": label,
                "N": r.character_count,
                "n(A)": r.count_a,
                "n(B)": r.count_b,
                "n(A,B)": r.cooccurrence_count,
                "Support": r.support,
                "기대 횟수": r.expected,
                "Lift": r.lift,
                "Confidence A → B": r.confidence_a_to_b,
                "Confidence B → A": r.confidence_b_to_a,
                "근거 작품 수": len(summary.evidence_by_work),
                "최다 작품 비중": summary.top_share,
                "최소 동시 등장 충족": filters.meets_minimum(r.cooccurrence_count),
            }
        )
        for key, count in summary.evidence_by_work_key:
            details.append(
                {
                    "범위": label,
                    "매체": key.medium,
                    "작품": dataset.work_titles[key],
                    "작품 ID": key.work_id,
                    "근거 캐릭터 수": count,
                }
            )
    st.caption(
        "작품은 매체와 내부 작품 ID로 구분합니다. 최다 작품 비중은 가장 많은 근거 캐릭터가 속한 작품의 수치 / n(A,B)입니다. Support·Confidence·최다 작품 비중은 0–1입니다. Lift는 1을 넘을 수 있습니다. 빈 지표는 분모가 0이라 정의되지 않습니다."
    )
    st.dataframe(rows, hide_index=True)
    if details:
        st.dataframe(details, hide_index=True)
    else:
        st.info("비교 범위에서 두 트로프를 함께 가진 캐릭터가 없습니다.")
