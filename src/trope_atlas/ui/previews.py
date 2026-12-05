"""Fixed visual examples for the DG-6 review."""

from dataclasses import dataclass

import plotly.graph_objects as go
import streamlit as st

from trope_atlas.ui.theme import GRAPH_SECONDARY

NOTICE = "GUI 미리보기 — 실제 분석 결과가 아닙니다."


@dataclass(frozen=True)
class Preview:
    title: str
    description: str
    controls: tuple[tuple[str, str], ...]
    rows: tuple[tuple[str, ...], ...]
    columns: tuple[str, ...]
    selection: tuple[tuple[str, str], ...]
    chart: str


_PAGES = {
    "시대별 탐색": (
        Preview(
            "연대기",
            "가상 공개 연도를 기준으로 배치합니다. 세로 레인은 겹침을 줄입니다.",
            (
                ("표시 단위", "작품"),
                ("연도 범위", "1990–2020년"),
                ("연도 미확인", "1개"),
            ),
            (
                ("1995", "달빛 항로", "작품"),
                ("2007", "안개 기록관", "작품"),
                ("2018", "유리 항구", "작품"),
            ),
            ("예시 연도", "가상 작품", "단위"),
            (
                ("선택 예시", "안개 기록관"),
                ("가상 공개 연도", "2007년"),
                ("연도 표시", "예시 4개 중 3개"),
            ),
            "timeline",
        ),
        Preview(
            "등장 추세",
            "시기별 등장 비율을 각 시대의 분모와 함께 비교합니다.",
            (
                ("트로프 조합", "정의 중시 · 책임감"),
                ("연도 범위", "1990–2020년"),
                ("지표", "캐릭터 기준 등장 비율"),
            ),
            (
                ("1990년대", "8 / 40", "20%"),
                ("2000년대", "15 / 50", "30%"),
                ("2010년대", "12 / 60", "20%"),
            ),
            ("예시 구간", "등장 / 분모", "등장 비율"),
            (
                ("선택 예시", "2000년대"),
                ("분모", "예시 캐릭터 50명"),
                ("해석", "작품 편중과 표본 수 함께 확인"),
            ),
            "trend",
        ),
        Preview(
            "캐릭터 유형 변천",
            "Jaccard 유사도는 교집합을 합집합으로 나눈 값입니다. 연결선은 구조적 유사성을 보여 줍니다.",
            (
                ("연도 범위", "1990–2020년"),
                ("구성 유사도", "33⅓% 이상"),
                ("표시 대상", "예시 후보 A–D"),
            ),
            (
                ("A → B", "정의 중시 · 규칙 준수", "책임감"),
                ("B → D", "정의 중시", "독자 판단"),
            ),
            ("예시 연결", "공통 트로프", "달라진 트로프"),
            (
                ("선택 연결", "후보 A → 후보 B"),
                ("공통 구성", "정의 중시 · 규칙 준수"),
                ("A에만 등장", "독자 판단"),
                ("B에만 등장", "책임감"),
                ("예시 구성 유사도", "50%"),
            ),
            "evolution",
        ),
    ),
}


def _chart(kind: str) -> go.Figure:
    color = GRAPH_SECONDARY[st.context.theme.type or "light"]
    figure = go.Figure()
    if kind == "timeline":
        figure.add_scatter(
            x=[1995, 2007, 2018],
            y=[1, 1, 1],
            text=["달빛 항로", "안개 기록관", "유리 항구"],
            textposition="top center",
            mode="lines+markers+text",
            name="가상 작품",
            line={"color": color},
        )
        figure.update_xaxes(title="가상 공개 시작 연도", tickvals=[1995, 2007, 2018])
        figure.update_yaxes(visible=False, range=[0.8, 1.25])
    elif kind == "trend":
        figure.add_scatter(
            x=["1990년대", "2000년대", "2010년대"],
            y=[0.2, 0.3, 0.2],
            mode="lines+markers",
            name="정의 중시",
            line={"color": color},
        )
        figure.update_yaxes(title="등장 비율", tickformat=".0%", rangemode="tozero")
    else:
        figure.add_scatter(
            x=[1995, 2005, 2015, None, 1995, 2005, 2015],
            y=[1, 1.4, 1.2, None, 1, 0.6, 1.2],
            mode="lines",
            name="예시 연결",
            line={"color": color},
        )
        figure.add_scatter(
            x=[1995, 2005, 2005, 2015],
            y=[1, 1.4, 0.6, 1.2],
            mode="markers+text",
            text=["후보 A", "후보 B", "후보 C", "후보 D"],
            textposition="top center",
            name="예시 후보",
            marker={"color": color, "size": 14},
        )
        figure.update_xaxes(
            tickvals=[1995, 2005, 2015], ticktext=["1990년대", "2000년대", "2010년대"]
        )
        figure.update_yaxes(visible=False, range=[0.35, 1.75])
    figure.update_layout(
        height=520,
        font={"size": 12},
        margin={"l": 12, "r": 18, "t": 24, "b": 40},
        showlegend=True,
        legend={"orientation": "h", "y": 1.03, "font": {"size": 13}},
    )
    return figure


def _render_panel(page: Preview) -> None:
    st.subheader(page.title)
    st.caption(page.description)
    with st.container(border=True, key=f"ta_preview_controls_{page.chart}"):
        for column, (label, value) in zip(
            st.columns(len(page.controls)), page.controls, strict=True
        ):
            options = {
                "표시 단위": ("작품", "캐릭터"),
                "지표": ("등장 수", "캐릭터 기준 등장 비율", "작품 기준 등장 비율"),
                "매체": ("전체 매체", "애니메이션", "실사", "미확인"),
            }.get(label, (value,))
            if label == "연도 범위":
                column.slider(
                    label,
                    1990,
                    2020,
                    (1990, 2020),
                    disabled=True,
                    key=f"preview_year_{page.chart}",
                )
            elif label == "구성 유사도":
                column.slider(
                    label,
                    0,
                    100,
                    33,
                    format="%d%%",
                    disabled=True,
                    key="preview_similarity",
                )
            else:
                column.selectbox(
                    label,
                    options,
                    index=options.index(value),
                    disabled=True,
                    key=f"preview_{page.chart}_{label}",
                )
    with st.container(key=f"ta_chart_panel_{page.chart}"):
        results, selection = st.columns((3, 1))
        with results:
            chart = _chart(page.chart)
            st.caption(NOTICE)
            st.plotly_chart(
                chart, key=f"preview_chart_{page.chart}", config={"displaylogo": False}
            )
            if st.button("차트 확대", key=f"preview_expand_{page.chart}"):
                _enlarge_chart(chart, page.chart)
        with selection, st.container(border=True, key=f"ta_inspector_{page.chart}"):
            with st.expander("선택 정보", expanded=True):
                for label, value in page.selection:
                    st.caption(label)
                    st.write(value)
    st.caption("고정 예시 목록")
    st.dataframe(
        [dict(zip(page.columns, row, strict=True)) for row in page.rows],
        hide_index=True,
    )


@st.dialog("차트 확대", width="large")
def _enlarge_chart(chart, kind: str) -> None:
    with st.container(key="ta_enlarged_chart"):
        st.plotly_chart(
            chart.update_layout(height=675),
            key=f"preview_large_{kind}",
            height=675,
            config={"displaylogo": False},
        )


def render_preview(route: str) -> None:
    st.caption(f"홈 / 분석 미리보기 / {route}")
    st.header(route)
    st.info(NOTICE)
    pages = _PAGES[route]
    if len(pages) == 1:
        _render_panel(pages[0])
    else:
        for tab, page in zip(
            st.tabs([page.title for page in pages]), pages, strict=True
        ):
            with tab:
                _render_panel(page)
