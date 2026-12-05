"""Dataset-bound chronology, appearance trends and type evolution views."""

from dataclasses import dataclass, field, replace
from fractions import Fraction
from hashlib import sha256
from html import escape

import plotly.graph_objects as go
import streamlit as st

from trope_atlas.analysis.candidates import ECLAT_VERSION, work_distribution
from trope_atlas.analysis.eras import (
    DEFAULT_SETTINGS,
    ERA_VERSION,
    chronology,
    compare_eras,
    discover_eras,
    resolve_years,
    trends,
)
from trope_atlas.analysis.filters import AnalysisFilters
from trope_atlas.data.demo import DEMO_SOURCE, DEMO_V2_SOURCE, fictional_metadata

from .browse import open_detail
from .explorer import validate_panel
from .pagination import render_page_numbers
from .resources import MEDIA
from .result_table import (
    page_slice,
    render_selectable_results,
    retain_selection,
    toggle_selection,
)
from .workspace import Conditions

ERAS = "시대별 탐색"
TABS = ("연대기", "등장 추세", "캐릭터 유형 변천")
METRICS = {
    "등장 수": "count",
    "캐릭터 비율": "character_share",
    "작품 비율": "work_share",
}
CONNECTIONS = {
    "공통 항목 있음": Fraction(0),
    "1/3 · 33⅓%": Fraction(1, 3),
    "1/2 · 50%": Fraction(1, 2),
    "2/3 · 66⅔%": Fraction(2, 3),
    "1 · 100%": Fraction(1),
}


@dataclass(slots=True)
class EraState:
    conditions: Conditions = field(default_factory=Conditions)
    extra: tuple[str, ...] = ()
    period: tuple[int, int] | None = None
    years: dict | None = None
    timeline_cache: tuple | None = None
    discovery_cache: tuple | None = None
    selection: dict = field(default_factory=dict)
    tab: str = TABS[0]
    mode: str = "작품"
    metric: str = "등장 수"
    threshold: str = "1/3 · 33⅓%"


def _label(catalog, kind, key):
    entry = catalog[kind][key]
    return f"{entry.label} · {MEDIA[key.medium]}" if kind == "work" else entry.label


def _combo(catalog, keys):
    return " / ".join(_label(catalog, "trope", key) for key in keys) or "전체 사례"


def _controls(state, catalog, coverage, incoming):
    if incoming is not None:
        for key in ("medium", "works", "all", "combo"):
            st.session_state.pop(f"d6_{key}", None)
    current = incoming or state.conditions
    filters = current.filters
    with st.expander("범위 및 조합"):
        with st.form("d6_conditions"):
            left, right = st.columns(2)
            medium = left.selectbox(
                "매체",
                tuple(MEDIA),
                index=tuple(MEDIA).index(filters.medium),
                format_func=MEDIA.__getitem__,
                key="d6_medium",
            )
            works = right.multiselect(
                "작품",
                tuple(catalog["work"]),
                default=filters.work_keys or (),
                format_func=lambda key: _label(catalog, "work", key),
                key="d6_works",
            )
            all_works = right.checkbox(
                "작품 미선택 시 전체 적용",
                value=filters.work_keys is None,
                key="d6_all",
            )
            combo = left.multiselect(
                "기준 조합 (전체 AND)",
                tuple(catalog["trope"]),
                default=current.tropes,
                format_func=lambda key: _label(catalog, "trope", key),
                key="d6_combo",
            )
            extra = right.multiselect(
                "비교 조합 (전체 AND, 선택 사항)",
                tuple(catalog["trope"]),
                default=state.extra,
                format_func=lambda key: _label(catalog, "trope", key),
                key="d6_extra",
            )
            limit = left.checkbox(
                "연도 범위 지정", value=state.period is not None, key="d6_period"
            )
            start, end = state.period or coverage or (1980, 2026)
            first = left.number_input("시작 연도", 1000, 9999, start, key="d6_start")
            last = right.number_input("끝 연도", 1000, 9999, end, key="d6_end")
            if st.form_submit_button("조건 적용", type="primary"):
                if limit and first > last:
                    st.error("시작 연도는 끝 연도 이하여야 합니다.")
                    return
                state.conditions = Conditions(
                    AnalysisFilters(
                        medium=medium,
                        work_keys=None if all_works and not works else tuple(works),
                    ),
                    tuple(sorted(combo)),
                )
                state.extra = tuple(sorted(extra))
                state.period = (first, last) if limit else None


def render_eras(dataset, workspace, catalog, analysis=None):
    sources = {c.source_id for c in dataset.characters.values()}

    def validate():
        dataset.require_current_permission()
        if analysis:
            analysis.validate()
        if DEMO_SOURCE in sources:
            fictional_metadata(DEMO_SOURCE)

    validate()
    if workspace.eras is None:
        workspace.eras = EraState()
    state = workspace.eras
    if state.years is None:
        state.years = resolve_years(
            dataset, analysis.cache.store.metadata if analysis else None
        )
        validate()
    coverage = (1980, 2026) if sources == {DEMO_V2_SOURCE} else None
    st.header(ERAS)
    incoming = workspace.incoming.pop(ERAS, None)
    if incoming is not None:
        state.conditions = incoming
    _controls(state, catalog, coverage, incoming)
    scoped = state.conditions.filters.scope(dataset)
    scope = frozenset(dataset.characters) if scoped is None else scoped
    combos = (state.conditions.tropes,)
    if state.extra and state.extra != combos[0]:
        combos += (state.extra,)
    identity = (
        ERA_VERSION,
        workspace.fingerprint,
        sha256(repr(sorted(state.years.items())).encode()).hexdigest(),
        sha256(
            repr(sorted(dataset.characters[key].internal_id for key in scope)).encode()
        ).hexdigest(),
        state.period,
        coverage,
    )
    validate()
    if state.timeline_cache is None or state.timeline_cache[0] != (identity, combos):
        timeline = chronology(dataset, state.years, scope, state.period, coverage)
        series = trends(dataset, timeline, combos)
        matched = {
            year: dataset.matching_characters(combos[0], scope=members)
            for year, members in timeline.by_year.items()
        }
        validate()
        state.timeline_cache = ((identity, combos), timeline, series, matched)
    _, timeline, series, matched = state.timeline_cache
    known = sum(map(len, timeline.by_year.values()))
    unknown_works = len(work_distribution(dataset, timeline.unknown))
    filters = state.conditions.filters
    work_scope = (
        "전체 작품"
        if filters.work_keys is None
        else f"지정 작품 {len(filters.work_keys)}개"
    )
    st.caption(f"매체 · {MEDIA[filters.medium]} / {work_scope}")
    st.caption(
        f"적용 범위 {timeline.population:,}명 · 기간 내 연도 확인 {known:,}명 · "
        f"연도 미확인 {len(timeline.unknown):,}명 ({unknown_works:,}작품) · 기간 밖 {len(timeline.outside):,}명"
    )
    st.caption(f"기준 AND · {_combo(catalog, combos[0])}")
    st.caption("캐릭터의 위치는 소속 작품 시작 연도를 기준으로 배치합니다.")
    if coverage:
        st.caption("가상 작품 시작 연도 · 1980–2026 관측 범위 · 마지막 시대 2020–2026")
    if state.period:
        st.caption(f"적용 기간 {state.period[0]}–{state.period[1]}")
    else:
        st.caption("기간 미지정 · 전체 관측 범위")
    if not timeline.eras:
        st.info(
            "적용 기간에 해당하는 관측 구간이 없습니다."
            if state.period
            else "확인된 작품 시작 연도가 없습니다."
        )
    elif not known:
        st.info("적용 범위에서 확인된 작품 시작 연도가 없습니다.")

    def guarded():
        try:
            validate()
        except (OSError, RuntimeError, ValueError):
            workspace.eras = None
            raise

    @st.fragment
    def views():
        validate_panel(guarded)
        tabs = st.tabs(TABS, key="d6_tab", default=state.tab, on_change="rerun")
        state.tab = st.session_state["d6_tab"]
        validate_panel(guarded)
        if tabs[0].open:
            with tabs[0]:
                _timeline(dataset, workspace, catalog, state, matched, guarded)
        if tabs[1].open:
            with tabs[1]:
                _trends(
                    dataset,
                    workspace,
                    catalog,
                    state,
                    series,
                    combos,
                    identity,
                    guarded,
                )
        if tabs[2].open:
            with tabs[2]:
                _evolution(
                    dataset, workspace, catalog, state, timeline, identity, guarded
                )

    views()
    validate()


def _chart(figure, state, name, validate, *, revision=None, selectable=None):
    figure.update_layout(
        height=520,
        margin=dict(l=24, r=24, t=24, b=32),
        clickmode="event+select",
        dragmode="pan",
        uirevision=revision if revision is not None else name,
    )
    chart_key = f"d6_chart_{name}"

    def picked():
        validate_panel(validate)
        points = st.session_state[chart_key].selection.points
        if not points:
            return
        value = points[-1].get("customdata")
        if value is not None and (selectable is None or value in selectable):
            state.selection[name] = value

    validate_panel(validate)
    st.plotly_chart(
        figure,
        key=chart_key,
        on_select=picked,
        selection_mode="points",
        config={"displaylogo": False, "scrollZoom": True},
    )
    if st.button("차트 확대", key=f"d6_enlarge_{name}"):
        from .discovery import _enlarge_network

        _enlarge_network(figure, f"d6_{name}", validate)


def _table(rows, columns, identity, values, workspace, state, name):
    return render_selectable_results(
        rows,
        columns,
        identity,
        values,
        name=name,
        size=8,
        sorts=workspace.sorts,
        pages=workspace.tabs,
        selections=state.selection,
    )


def _evidence(dataset, workspace, catalog, members, name, validate):
    validate_panel(validate)
    if not members:
        st.caption("일치 사례가 없습니다.")
        return
    entries = [
        catalog["character"][dataset.characters[key].internal_id] for key in members
    ]
    entries.sort(key=lambda item: (item.label.casefold(), item.key))
    with st.container(height=265, border=False):
        search = (
            st.text_input("근거 검색", key=f"d6_evidence_{name}").strip().casefold()
        )
        matches = []
        for entry in entries:
            work = catalog["work"][entry.work]
            if not search or search in f"{entry.label} {work.label}".casefold():
                matches.append((entry, work))
        page_name = f"d6_evidence_{name}"
        page, current, pages = page_slice(matches, workspace.tabs, page_name, 12)
        for entry, work in page:
            if st.button(
                f"{entry.label} · {work.label}",
                key=f"d6_e_{name}_{entry.key}",
            ):
                validate_panel(validate)
                open_detail(workspace, entry)
                st.rerun()
        if not matches:
            st.caption("검색에 일치하는 근거가 없습니다.")
        render_page_numbers(workspace.tabs, page_name, current, pages, "bottom")


def _timeline(dataset, workspace, catalog, state, matched, validate):
    mode = st.segmented_control(
        "표시", ("작품", "캐릭터"), default=state.mode, key="d6_mode"
    )
    state.mode = mode or state.mode
    kind = "character" if mode == "캐릭터" else "work"
    rows = {}
    for year, members in matched.items():
        for member in members:
            character = dataset.characters[member]
            key = character.internal_id if kind == "character" else character.work_key
            rows.setdefault(year, {})[key] = catalog[kind][key]
    years = [year for year, entries in rows.items() if entries]
    selected = retain_selection(state.selection, f"timeline_{kind}", years)
    name = f"timeline_{kind}"
    figure = go.Figure(
        go.Scatter(
            x=years,
            y=[len(rows[year]) for year in years],
            mode="markers",
            customdata=years,
            marker=dict(
                size=[15 if year == selected else 9 for year in years], color="#718347"
            ),
            hovertemplate="%{x}년 · %{y}<extra></extra>",
        )
    )
    figure.update_xaxes(title="작품 시작 연도", tickformat="d")
    figure.update_yaxes(title=f"일치 {mode} 수", rangemode="tozero")
    with st.container(key="ta_d6_timeline"):
        chart, detail = st.columns((3, 1))
        with chart:
            _chart(figure, state, name, validate)
        with detail:
            st.markdown("**선택 연도**")
            if selected is None:
                st.caption("차트 또는 연도 목록에서 선택하세요.")
            else:
                people = matched[selected]
                works = work_distribution(dataset, people)
                st.write(f"{selected}년 · {len(people)}명 · {len(works)}작품")
                query = (
                    st.text_input(f"{mode} 검색", key="d6_timeline_query")
                    .strip()
                    .casefold()
                )
                with st.container(height=320, border=False):
                    entries = sorted(
                        rows[selected].values(),
                        key=lambda entry: (entry.label, entry.key),
                    )
                    for entry in entries:
                        if query in entry.label.casefold():
                            work = entry.work if kind == "character" else entry.key
                            year = state.years[work]
                            evidence = "가상 연도" if year.fictional else "검증된 연도"
                            if st.button(
                                f"{_label(catalog, kind, entry.key)} · {evidence}",
                                key=f"d6_timeline_{entry.key}",
                            ):
                                validate_panel(validate)
                                open_detail(workspace, entry)
                                st.rerun()
    if not years:
        st.info("연도와 현재 AND 조건이 일치하는 사례가 없습니다.")
    _table(
        years,
        (("연도", int, False), (f"{mode} 수", lambda y: len(rows[y]), True)),
        int,
        lambda y: (f"{y}년", len(rows[y])),
        workspace,
        state,
        name,
    )


def _trends(dataset, workspace, catalog, state, series, combos, identity, validate):
    metric = st.segmented_control(
        "지표", tuple(METRICS), default=state.metric, key="d6_metric"
    )
    state.metric = metric or state.metric
    attr = METRICS[state.metric]
    name = "trend"
    rows = [
        (f"{index}:{row.era.decade}", index, row)
        for index, group in enumerate(series)
        for row in group
    ]
    by_id = {key: (index, row) for key, index, row in rows}
    selected = retain_selection(state.selection, name, by_id)
    figure = go.Figure()
    for index, group in enumerate(series):
        keys = [f"{index}:{row.era.decade}" for row in group]
        figure.add_scatter(
            x=[row.era.label for row in group],
            y=[getattr(row, attr) for row in group],
            name=escape(_combo(catalog, combos[index])),
            mode="lines+markers",
            customdata=keys,
            marker=dict(size=[14 if key == selected else 8 for key in keys]),
            line=dict(color=("#718347", "#B96930")[index]),
            connectgaps=False,
        )
    figure.update_layout(hovermode="closest")
    figure.update_yaxes(
        title=state.metric,
        tickformat=".0%" if attr != "count" else ",d",
        rangemode="tozero",
    )
    st.caption(
        "작은 표본과 특정 작품 편중은 추세 해석에 영향을 줍니다. 기록 범위의 관측값입니다."
    )
    with st.container(key="ta_analysis_two_trend"):
        chart, detail = st.columns((3, 1))
        with chart:
            _chart(
                figure,
                state,
                name,
                validate,
                revision=str((identity, combos, attr)),
                selectable=by_id,
            )
        with detail:
            st.markdown("**시대별 근거**")
            if selected:
                index, row = by_id[selected]
                st.write(f"{row.era.label} · {_combo(catalog, combos[index])}")
                _evidence(dataset, workspace, catalog, row.members, selected, validate)
            else:
                st.caption("차트 또는 표에서 시대를 선택하세요.")

    def percent(value):
        return "미정" if value is None else f"{value:.1%}"

    def values(item):
        _, index, row = item
        return (
            f"{row.era.label} · {'기준' if index == 0 else '비교'}",
            len(row.era.members),
            row.era.works,
            row.count if row.count is not None else "미정",
            row.works if row.era.works else "미정",
            percent(row.character_share),
            percent(row.work_share),
            percent(row.max_work_share),
        )

    columns = (
        ("시대·조합", lambda item: item[2].era.decade * 2 + item[1], False),
        ("전체 캐릭터", lambda item: len(item[2].era.members), True),
        ("전체 작품", lambda item: item[2].era.works, True),
        ("일치 캐릭터", lambda item: item[2].count, True),
        ("일치 작품", lambda item: item[2].works if item[2].era.works else None, True),
        ("캐릭터 비율", lambda item: item[2].character_share, True),
        ("작품 비율", lambda item: item[2].work_share, True),
        ("최대 작품 편중", lambda item: item[2].max_work_share, True),
    )
    _table(rows, columns, lambda item: item[0], values, workspace, state, name)


def _evolution(dataset, workspace, catalog, state, timeline, identity, validate):
    cached = state.discovery_cache
    previous = cached[0][1] if cached else DEFAULT_SETTINGS
    with st.form("d6_discovery"):
        first, second, third = st.columns(3)
        count = first.number_input(
            "최소 등장 수", 1, 10000, previous.min_count, key="d6_count"
        )
        works = second.number_input(
            "최소 작품 수", 1, 10000, previous.min_works, key="d6_works_min"
        )
        lift = third.number_input(
            "최소 lift", 0.0, 100.0, previous.min_lift, key="d6_lift"
        )
        support = first.number_input(
            "최소 support (%)", 0.0, 100.0, previous.min_support * 100, key="d6_support"
        )
        trope_limit = second.number_input(
            "시대별 트로프 상한", 2, 160, previous.trope_limit, key="d6_trope_limit"
        )
        run = st.form_submit_button("시대별 후보 탐색", type="primary")
    if run:
        config = replace(
            DEFAULT_SETTINGS,
            min_count=count,
            min_works=works,
            min_lift=lift,
            min_support=support / 100,
            trope_limit=trope_limit,
        )
        key = (identity, config, ECLAT_VERSION)
        validate_panel(validate)
        if cached is None or cached[0] != key:
            try:
                bounded, results = discover_eras(dataset, timeline, config)
            except ValueError as error:
                st.warning(str(error))
                return
            relations = compare_eras(results)
            nodes = {
                (era, candidate.tropes): (-index, candidate)
                for era, result in results.items()
                for index, candidate in enumerate(result.candidates)
            }
            validate_panel(validate)
            cached = state.discovery_cache = (key, bounded, results, relations, nodes)
    if cached is None or cached[0][0] != identity:
        st.info("적용 범위의 유형 후보와 관계를 보려면 시대별 후보 탐색을 실행하세요.")
        return
    _, bounded, results, relations, nodes = cached
    threshold = st.select_slider(
        "유형 연결 조건", tuple(CONNECTIONS), value=state.threshold, key="d6_threshold"
    )
    state.threshold = threshold
    total, edges = relations.select(CONNECTIONS[threshold])
    st.caption(
        f"비교 가능한 쌍 {relations.pairs:,} · 양의 유사도 {relations.positive:,} · 조건 충족 {total:,} · 표시 {len(edges):,}"
    )
    st.caption(
        f"후보 순위는 등장 수 내림차순 및 안정 ID 순입니다. 시대당 방문 예산 {bounded.visit_limit:,}, "
        f"후보 최대 {bounded.result_limit}개. 관계는 유사도 내림차순, 동률은 시대와 조합 ID 순입니다."
    )
    st.caption(
        "시간 순서에 따른 구성 유사도입니다. 탐색에서 후보가 발견되지 않은 시대에도 그 유형이 존재할 수 있습니다."
    )
    eras = {era.decade: era for era in timeline.eras}
    diagnostics = [
        {
            "시대": eras[era].label,
            "분모": result.population,
            "탐색 트로프": f"{len(result.searched_tropes)}/{result.available_tropes}",
            "방문": result.visited,
            "탐색": "완료" if result.complete else "부분",
            "발견": result.matched,
            "표시": len(result.candidates),
            "발견 후 생략": result.matched - len(result.candidates),
        }
        for era, result in results.items()
    ]
    with st.expander("시대별 탐색 범위 및 생략 후보"):
        st.dataframe(diagnostics, hide_index=True)
    node_ids = {node: f"n:{node[0]}:{','.join(node[1])}" for node in nodes}
    edge_ids = [
        (f"e:{node_ids[edge.earlier]}:{node_ids[edge.later]}", edge) for edge in edges
    ]
    by_node = {key: node for node, key in node_ids.items()}
    by_edge = dict(edge_ids)
    name = "evolution"
    selected = retain_selection(state.selection, name, by_node.keys() | by_edge.keys())
    figure = go.Figure()
    for persistent, label, color in (
        (True, "동일 조합 지속", "#778846"),
        (False, "구성 차이", "#B87545"),
    ):
        x, y = [], []
        centers = []
        for key, edge in edge_ids:
            if (edge.similarity == 1) == persistent:
                left, right = edge.earlier[0], edge.later[0]
                low, high = nodes[edge.earlier][0], nodes[edge.later][0]
                x.extend((left, right, None))
                y.extend((low, high, None))
                centers.append(
                    ((left + right) / 2, (low + high) / 2, key, str(edge.similarity))
                )
        if centers:
            figure.add_scatter(
                x=x,
                y=y,
                mode="lines",
                name=label,
                line=dict(color=color),
                hoverinfo="skip",
            )
            figure.add_scatter(
                x=[point[0] for point in centers],
                y=[point[1] for point in centers],
                mode="markers",
                customdata=[point[2] for point in centers],
                text=[point[3] for point in centers],
                hovertemplate="구성 유사도 %{text}<extra></extra>",
                marker=dict(
                    color=color,
                    symbol="diamond",
                    size=[12 if point[2] == selected else 7 for point in centers],
                ),
                showlegend=False,
            )
    figure.add_scatter(
        x=[node[0] for node in nodes],
        y=[value[0] for value in nodes.values()],
        mode="markers",
        name="유형 후보",
        customdata=list(node_ids.values()),
        text=[escape(_combo(catalog, node[1])) for node in nodes],
        hovertemplate="%{text}<extra></extra>",
        marker=dict(
            color="#536339",
            size=[15 if key == selected else 9 for key in node_ids.values()],
        ),
    )
    figure.update_xaxes(
        tickvals=list(eras), ticktext=[era.label for era in eras.values()]
    )
    figure.update_yaxes(showticklabels=False)
    with st.container(key="ta_d6_evolution"):
        chart, detail = st.columns((3, 1))
        with chart:
            _chart(figure, state, name, validate)
        with detail:
            st.markdown("**유형 변천 상세**")
            chosen = ()
            if selected in by_node:
                chosen = (by_node[selected],)
            elif selected in by_edge:
                edge = by_edge[selected]
                st.write(
                    f"구성 유사도 {edge.similarity} · {float(edge.similarity):.1%}"
                )
                for label, keys in (
                    ("공통", edge.common),
                    ("이전 시대 조합에만", edge.earlier_only),
                    ("이후 시대 조합에만", edge.later_only),
                ):
                    st.write(f"{label} · {_combo(catalog, keys) if keys else '없음'}")
                chosen = (edge.earlier, edge.later)
            else:
                st.caption("차트 또는 목록에서 후보나 관계를 선택하세요.")
            for index, node in enumerate(chosen):
                era = eras[node[0]]
                candidate = nodes[node][1]
                st.write(f"{era.label} · {_combo(catalog, node[1])}")
                st.caption(
                    f"{candidate.count}명 · support {candidate.support:.1%} · lift {candidate.lift:.2f} · "
                    f"{candidate.work_count}작품 · 최대 작품 편중 {candidate.max_work_share:.1%}"
                )
                members = dataset.matching_characters(node[1], scope=era.members)
                _evidence(
                    dataset, workspace, catalog, members, f"node_{index}", validate
                )
    if not nodes:
        st.info("탐색 조건을 충족한 후보가 없습니다.")
    else:
        kind = st.segmented_control(
            "목록", ("후보", "관계"), default="후보", key="d6_rows"
        )
        if kind == "관계":
            labels = [
                (
                    key,
                    f"{eras[edge.earlier[0]].label} {_combo(catalog, edge.earlier[1])} → "
                    f"{eras[edge.later[0]].label} {_combo(catalog, edge.later[1])}",
                    float(edge.similarity),
                )
                for key, edge in edge_ids
            ]
        else:
            labels = [
                (
                    key,
                    f"{eras[node[0]].label} · {_combo(catalog, node[1])}",
                    nodes[node][1].count,
                )
                for node, key in node_ids.items()
            ]
        _evolution_list(labels, kind, workspace, state)


def _evolution_list(rows, kind, workspace, state):
    query = st.text_input("목록 검색", key="d6_evo_search").casefold().strip()
    metric = "구성 유사도" if kind == "관계" else "등장 수"
    sort = st.segmented_control(
        "정렬",
        ("기본 순서", f"{metric} 높은 순"),
        default="기본 순서",
        key="d6_evo_sort",
    )
    filtered = [row for row in rows if query in row[1].casefold()]
    if sort and sort != "기본 순서":
        filtered.sort(key=lambda row: -row[2])
    name = "d6_edge_rows" if kind == "관계" else "d6_node_rows"
    page, current, pages = page_slice(filtered, workspace.tabs, name, 8)
    for key, label, value in page:
        st.button(
            f"{label} · {value:.1%}" if kind == "관계" else f"{label} · {value}명",
            key=f"d6_row_{key}",
            type="primary" if state.selection.get("evolution") == key else "secondary",
            on_click=toggle_selection,
            args=(state.selection, "evolution", key),
            width="stretch",
        )
    if not filtered:
        st.caption("표시할 항목이 없습니다.")
    render_page_numbers(workspace.tabs, name, current, pages, "bottom")
