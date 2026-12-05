"""Fixed visual examples for the DG-6 review."""

from dataclasses import dataclass

import plotly.graph_objects as go
import streamlit as st

from trope_atlas.ui.theme import GRAPH_SECONDARY, MEDIA_COLORS

PREVIEW_ENTRY = "다항목 유형 후보 탐색"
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
    PREVIEW_ENTRY: (
        Preview(
            PREVIEW_ENTRY,
            "함께 등장하는 트로프를 묶고 근거 캐릭터와 작품을 검토합니다.",
            (
                ("분석 매체", "전체 매체"),
                ("최소 조합 크기", "3개"),
                ("정렬", "동시 등장 수"),
            ),
            (
                ("정의 중시 · 규칙 준수 · 책임감", "32명", "14개", "1.8"),
                ("독립 행동 · 숨은 연민 · 상실", "19명", "9개", "1.4"),
            ),
            ("유형 후보", "캐릭터", "작품", "연관성(lift)"),
            (
                ("예시 후보", "정의 중시 · 규칙 준수 · 책임감"),
                ("근거", "예시 캐릭터 32명 · 가상 작품 14개"),
            ),
            "candidates",
        ),
    ),
    "캐릭터 분포도": (
        Preview(
            "전체 캐릭터 지도",
            "기록된 특성의 분포와 이웃을 살펴봅니다. UMAP 1과 UMAP 2 축에는 성격적 의미가 없습니다.",
            (
                ("트로프", "정의 중시"),
                ("매체", "전체 매체"),
                ("작품 범위", "전체 작품"),
                ("강조 방식", "선택 캐릭터"),
            ),
            (
                ("별빛 항해사", "달빛 항로", "정의 중시 · 책임감"),
                ("잔물결 기록자", "안개 기록관", "기록 집착 · 책임감"),
            ),
            ("예시 캐릭터", "가상 작품", "기록된 트로프"),
            (
                ("선택 캐릭터", "별빛 항해사"),
                ("가상 작품", "달빛 항로"),
                ("매체", "애니메이션"),
                ("기록된 트로프", "책임감 · 정의 중시"),
                ("원본 유사도", "후속 구현에서 제공"),
            ),
            "map",
        ),
        Preview(
            "캐릭터 특성 비교",
            "X/Y 점수는 축에 지정한 트로프 중 기록된 항목의 비율입니다. 0%는 해당 성격의 부재를 증명하지 않습니다.",
            (
                ("X축 · 정의 관련 기록", "정의 중시 · 규칙 준수"),
                ("Y축 · 전투 관련 기록", "도전 선호 · 단호한 행동"),
                ("동점 처리", "같은 좌표의 목록 표시"),
            ),
            (
                ("별빛 항해사", "2/2", "1/2"),
                ("잔물결 기록자", "1/2", "1/2"),
                ("유리 정찰자", "1/2", "2/2"),
            ),
            ("예시 캐릭터", "정의 관련 기록", "전투 관련 기록"),
            (
                ("선택 예시", "별빛 항해사"),
                ("X축 근거", "정의 중시 · 규칙 준수"),
                ("Y축 근거", "단호한 행동"),
            ),
            "axes",
        ),
    ),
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
    if kind in ("map", "axes"):
        axes = kind == "axes"
        points = (
            (
                (0, 0.25, 0.25, 0.5, 0.5, 0.75, 1, 1),
                (0.5, 0.25, 0.75, 0, 0.5, 0.75, 0.5, 1),
            )
            if axes
            else (
                (-2.1, -1.5, -1.1, -0.2, 0.4, 1.2, 1.6, 2),
                (0.1, 0.9, 0.4, -0.9, -0.5, 1, 0.6, 0.2),
            )
        )
        for offset, (medium, label) in enumerate(
            (("animated", "애니메이션"), ("live", "실사"))
        ):
            figure.add_scatter(
                x=points[0][offset::2],
                y=points[1][offset::2],
                mode="markers",
                name=label,
                marker={"color": MEDIA_COLORS[medium], "size": 13},
            )
        if axes:
            figure.update_xaxes(range=[0, 1])
            figure.update_yaxes(range=[0, 1])
        figure.add_scatter(
            x=[points[0][-2]],
            y=[points[1][-2]],
            mode="markers",
            name="선택 예시",
            marker={
                "color": color,
                "size": 20,
                "symbol": "diamond-open",
                "line": {"width": 2},
            },
        )
        figure.update_xaxes(
            title="정의 관련 기록" if axes else "UMAP 1",
            tickformat=".0%" if axes else None,
        )
        figure.update_yaxes(
            title="전투 관련 기록" if axes else "UMAP 2",
            tickformat=".0%" if axes else None,
        )
    elif kind == "timeline":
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


def _render_panel(page: Preview, axis_examples=None, axis_labels=None) -> None:
    st.subheader(page.title)
    st.caption(page.description)
    with st.container(border=True, key=f"ta_preview_controls_{page.chart}"):
        if page.chart == "axes":
            x, y = st.columns(2)
            for column, (axis, name, tropes) in zip(
                (x, y),
                axis_examples
                or (
                    ("X", "정의 관련 기록", ("정의 중시", "규칙 준수")),
                    ("Y", "전투 관련 기록", ("도전 선호", "단호한 행동")),
                ),
                strict=True,
            ):
                with column:
                    st.subheader(f"{axis}축 설정")
                    st.text_input(
                        "축 이름", name, key=f"preview_name_{axis}", disabled=True
                    )
                    st.multiselect(
                        "구성 트로프",
                        tropes,
                        default=tropes,
                        format_func=(axis_labels.__getitem__ if axis_labels else str),
                        placeholder="항목을 선택하세요",
                        key=f"preview_tropes_{axis}",
                        disabled=True,
                    )
                    add, reset = st.columns(2)
                    add.button("트로프 추가", key=f"preview_add_{axis}", disabled=True)
                    reset.button("초기화", key=f"preview_reset_{axis}", disabled=True)
        else:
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


def render_candidate_preview(size: int) -> None:
    example = _PAGES[PREVIEW_ENTRY][0]
    st.info(NOTICE)
    st.button("후보 탐색", disabled=True, key="dg_prototype_run")
    rows = [
        {
            "트로프 조합": name if size == 3 else f"{name} · {extra}",
            "등장 캐릭터 수": characters,
            "등장 작품 수": works,
            "등장 비율": support,
            "연관성(lift)": lift,
        }
        for (name, characters, works, lift), extra, support in zip(
            example.rows, ("단호한 행동", "기록 집착"), ("8%", "4.75%"), strict=True
        )
    ]
    st.caption(NOTICE)
    st.dataframe(rows, hide_index=True)
    with st.expander("선택 정보"):
        st.write(rows[0]["트로프 조합"])
        st.caption("등장 근거 · 작품 편중 · 후속 분석")


def render_preview(route: str, axis_examples=None, axis_labels=None) -> None:
    st.caption(f"홈 / 분석 미리보기 / {route}")
    st.header(route)
    st.info(NOTICE)
    pages = _PAGES[route]
    if len(pages) == 1:
        _render_panel(pages[0], axis_examples, axis_labels)
    else:
        for tab, page in zip(
            st.tabs([page.title for page in pages]), pages, strict=True
        ):
            with tab:
                _render_panel(page, axis_examples, axis_labels)
