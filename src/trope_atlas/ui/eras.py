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
from .theme import (
    EVOLUTION_CANDIDATE,
    EVOLUTION_CHANGE,
    EVOLUTION_PERSISTENCE,
    GRAPH_SECONDARY,
    PRIMARY,
    SELECTION_OUTLINE,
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
    list_queries: dict[str, str] = field(default_factory=dict)
    list_sorts: dict[str, str] = field(default_factory=dict)
    tab: str = TABS[0]
    mode: str = "작품"
    metric: str = "등장 수"
    edge_limit: int = 160
    row_kind: str = "후보"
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

    def restore(reset=False):
        for key in (
            "medium",
            "works",
            "all",
            "combo",
            "extra",
            "period",
            "start",
            "end",
        ):
            st.session_state.pop(f"d6_{key}", None)
        if reset:
            start, end = coverage or (1980, 2026)
            st.session_state.update(
                d6_medium=AnalysisFilters().medium,
                d6_works=[],
                d6_all=True,
                d6_combo=[],
                d6_extra=[],
                d6_period=False,
                d6_start=start,
                d6_end=end,
            )

    with st.expander("범위 및 조합"):
        with st.form("ta_d6_conditions"):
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
                placeholder="작품을 선택하세요",
            )
            all_works = right.checkbox(
                "작품 미선택 시 전체 적용",
                value=filters.work_keys is None,
                key="d6_all",
            )
            left, right = st.columns(2)
            combo = left.multiselect(
                "기준 조합 (전체 AND)",
                tuple(catalog["trope"]),
                default=current.tropes,
                format_func=lambda key: _label(catalog, "trope", key),
                key="d6_combo",
                placeholder="기준 트로프를 선택하세요",
            )
            extra = right.multiselect(
                "비교 조합 (전체 AND, 선택 사항)",
                tuple(catalog["trope"]),
                default=state.extra,
                format_func=lambda key: _label(catalog, "trope", key),
                key="d6_extra",
                placeholder="비교 트로프를 선택하세요",
            )
            with st.container(key="ta_d6_period"):
                period, left, right = st.columns(3, vertical_alignment="bottom")
                limit = period.checkbox(
                    "연도 범위 지정", value=state.period is not None, key="d6_period"
                )
                start, end = state.period or coverage or (1980, 2026)
                first = left.number_input(
                    "시작 연도", 1000, 9999, start, key="d6_start"
                )
                last = right.number_input("끝 연도", 1000, 9999, end, key="d6_end")
            apply, reset, cancel = st.columns(3)
            submitted = apply.form_submit_button("조건 적용", type="primary")
            reset.form_submit_button("초기화", on_click=restore, args=(True,))
            cancel.form_submit_button("조건 편집 취소", on_click=restore)
            if submitted:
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
    focus = workspace.detail_era_focus
    if focus is not None:
        workspace.detail_era_focus = None
        state.tab = TABS[0]
        state.mode = "작품"
        if focus[2]:
            state.conditions = replace(state.conditions, tropes=())
            incoming = state.conditions
            state.period = None
            for key in ("period", "start", "end"):
                st.session_state.pop(f"d6_{key}", None)
        st.session_state.pop("d6_tab", None)
        st.session_state.pop("d6_mode", None)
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
    if focus is not None:
        work, year, _ = focus
        if dataset.work_key_to_characters[work].intersection(matched.get(year, ())):
            state.selection["timeline_work"] = year
        else:
            st.info(
                "현재 적용 범위와 기간에서 선택한 작품의 확인 연도를 표시할 수 없습니다."
            )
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
    if len(combos) > 1:
        st.caption(f"비교 AND · {_combo(catalog, combos[1])}")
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
                _timeline(
                    dataset,
                    workspace,
                    catalog,
                    state,
                    timeline,
                    matched,
                    (identity, combos[0]),
                    guarded,
                )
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
        margin=dict(l=24, r=24, t=figure.layout.margin.t or 24, b=32),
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
        max_height=320,
    )


def _evidence(dataset, workspace, catalog, members, name, validate):
    validate_panel(validate)
    if not members:
        st.caption("일치 사례가 없습니다.")
        return
    _detail_entries(
        workspace,
        catalog,
        [catalog["character"][dataset.characters[key].internal_id] for key in members],
        f"evidence_{name}",
        validate,
    )


def _detail_entries(workspace, catalog, entries, name, validate):
    @st.fragment
    def listing():
        validate_panel(validate)
        query = (
            st.text_input(
                "등장 대상 검색",
                key=f"d6_query_{name}",
                on_change=workspace.tabs.__setitem__,
                args=(name, 1),
                placeholder="이름으로 검색하세요",
            )
            .strip()
            .casefold()
        )
        matches = []
        for entry in entries:
            work = catalog["work"][entry.work] if entry.kind == "character" else entry
            label = (
                f"{entry.label} · {work.label}"
                if entry.kind == "character"
                else entry.label
            )
            label = f"{label} · {MEDIA[work.key.medium]}"
            if query in label.casefold():
                matches.append((label, entry))
        matches.sort(key=lambda item: (item[0].casefold(), item[1].key))
        page, current, pages = page_slice(matches, workspace.tabs, name, 12)
        if not matches:
            st.caption("검색에 일치하는 항목이 없습니다.")
        with st.container(height=320 if page else "content", border=False):
            for label, entry in page:
                if st.button(label, key=f"d6_{name}_{entry.key}", width="stretch"):
                    validate_panel(validate)
                    open_detail(workspace, entry)
                    st.rerun()
        render_page_numbers(workspace.tabs, name, current, pages, "bottom")
        validate_panel(validate)

    listing()


def _send_era_conditions(dataset, workspace, state, members, tropes, period, key):
    from .character_map import MAP
    from .portal import DISCOVERY

    choices = {"수동 조합 탐색": DISCOVERY, "캐릭터 분포도": MAP}
    target = st.selectbox(
        "전달 대상",
        tuple(choices),
        index=None,
        key=f"d6_target_{key}",
        placeholder="화면을 선택하세요",
    )
    if not st.button(
        "선택한 기간·조합 전달", key=f"d6_send_{key}", disabled=target is None
    ):
        return

    filters = state.conditions.filters
    works = tuple(sorted(work_distribution(dataset, members)))
    proposed = replace(filters, works=(), work_keys=works)
    if proposed.scope(dataset) == members:
        workspace.transfer = Conditions(proposed, tropes)
        workspace.transfer_context = (
            f"{period} · 해당 기간과 동일한 작품 범위 {len(works):,}개 · 분모 {len(members):,}명. "
            "작품 범위 전달을 해제하면 대상 화면의 기존 분모를 사용합니다."
        )
    else:
        workspace.transfer = Conditions(filters, tropes)
        workspace.transfer_exclusion = (
            f"{period} 기간은 대상 화면에서 지원되지 않으며 동일한 작품 범위로도 옮길 수 없습니다. "
            "기간을 제외하면 적용 범위와 분모가 달라질 수 있습니다."
        )
    workspace.transfer_target = choices[target]
    st.rerun()


def _timeline(
    dataset, workspace, catalog, state, timeline, matched, identity, validate
):
    mode = st.segmented_control(
        "표시", ("작품", "캐릭터"), default=state.mode, key="d6_mode"
    )
    state.mode = mode or state.mode
    kind = "character" if state.mode == "캐릭터" else "work"
    rows = {}
    for year, members in matched.items():
        for member in members:
            character = dataset.characters[member]
            key = character.internal_id if kind == "character" else character.work_key
            rows.setdefault(year, {})[key] = catalog[kind][key]
    years = sorted(rows)
    name = f"timeline_{kind}"
    selected = retain_selection(state.selection, name, years)
    counts = [len(rows[year]) for year in years]
    maximum = max(counts, default=1)
    offsets = [
        (24, 46, 68)[index % 3] * (-1 if index % 2 else 1)
        for index in range(len(years))
    ]
    theme = st.context.theme.type or "light"
    unit = "명" if kind == "character" else "작품"
    figure = go.Figure(
        go.Scatter(
            x=years,
            y=offsets,
            mode="markers",
            customdata=years,
            text=counts,
            marker=dict(
                size=[max(8, 20 * (count / maximum) ** 0.5) for count in counts],
                color=PRIMARY[theme],
                line=dict(
                    width=[3 if year == selected else 0 for year in years],
                    color=SELECTION_OUTLINE[theme],
                ),
            ),
            hovertemplate=f"%{{x}}년 · %{{text}}{unit}<extra></extra>",
        )
    )
    figure.add_hline(y=0, line_width=2, line_color=GRAPH_SECONDARY[theme])
    for year, offset in zip(years, offsets, strict=True):
        figure.add_shape(
            type="line",
            x0=year,
            x1=year,
            y0=0,
            y1=offset,
            layer="below",
            line=dict(width=1, color=GRAPH_SECONDARY[theme]),
        )
    bounds = (timeline.eras[0].start, timeline.eras[-1].end) if timeline.eras else None
    figure.update_xaxes(
        title="작품 시작 연도",
        tickformat="d",
        range=[bounds[0] - 0.5, bounds[1] + 0.5] if bounds else None,
    )
    figure.update_yaxes(visible=False, range=[-150, 150], fixedrange=True)
    with st.container(key="ta_analysis_three_timeline_years"):
        chart, detail, listing = st.columns(3)
        with chart:
            _chart(
                figure,
                state,
                name,
                validate,
                revision=str((identity, kind)),
                selectable=rows,
            )
            st.caption(
                "시간축 · 점 크기는 해당 연도 등장 수 · 위아래 위치에는 의미가 없습니다."
            )
            if not years:
                st.info("연도와 현재 AND 조건이 일치하는 사례가 없습니다.")
        with detail:
            st.markdown("#### 선택 연도")
            if selected is None:
                st.caption("차트 또는 연도 목록에서 선택하세요.")
            else:
                people = matched[selected]
                works = work_distribution(dataset, people)
                st.markdown(f"## {selected}년")
                st.write(f"해당 캐릭터 {len(people):,}명 · 해당 작품 {len(works):,}개")
                _detail_entries(
                    workspace, catalog, rows[selected].values(), "timeline", validate
                )
                _send_era_conditions(
                    dataset,
                    workspace,
                    state,
                    timeline.by_year[selected],
                    state.conditions.tropes,
                    f"{selected}년",
                    "timeline",
                )
        with listing:
            st.markdown("#### 연도 탐색")
            query = st.text_input(
                "연도 검색",
                value=state.list_queries.get(name, ""),
                key=f"d6_year_query_{kind}",
                placeholder="연도 입력",
                on_change=workspace.tabs.__setitem__,
                args=(name, 1),
            ).strip()
            state.list_queries[name] = query
            filtered = [year for year in years if query in str(year)]
            page, current, pages = page_slice(filtered, workspace.tabs, name, 10)
            if not filtered:
                st.caption("표시할 연도가 없습니다.")
            with st.container(height=420 if page else "content", border=False):
                for year in page:
                    st.button(
                        f"{'✓ ' if year == selected else ''}{year}년 · {len(rows[year]):,}{unit}",
                        key=f"dg_row_{name}_{year}",
                        width="stretch",
                        type="primary" if year == selected else "secondary",
                        on_click=toggle_selection,
                        args=(state.selection, name, year),
                    )
            render_page_numbers(workspace.tabs, name, current, pages, "bottom")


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
            st.markdown("**시대별 상세 정보**")
            if selected:
                index, row = by_id[selected]
                st.write(f"{row.era.label} · {_combo(catalog, combos[index])}")
                people = "미정" if row.count is None else f"{row.count:,}명"
                works = f"{row.works:,}개" if row.era.works else "미정"
                st.caption(f"등장 캐릭터 {people} · 등장 작품 {works}")
                _evidence(dataset, workspace, catalog, row.members, selected, validate)
                _send_era_conditions(
                    dataset,
                    workspace,
                    state,
                    row.era.members,
                    combos[index],
                    f"{row.era.start}–{row.era.end}년",
                    "trend",
                )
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
    controls, display = st.columns(2)
    threshold = controls.select_slider(
        "유형 연결 조건", tuple(CONNECTIONS), value=state.threshold, key="d6_threshold"
    )
    state.threshold = threshold
    state.edge_limit = display.selectbox(
        "표시 관계 수",
        (20, 40, 80, 160),
        index=(20, 40, 80, 160).index(state.edge_limit),
        key="d6_edge_limit",
    )
    eligible = [
        edge for edge in relations.edges if edge.similarity >= CONNECTIONS[threshold]
    ]
    total = len(eligible)
    st.caption(
        f"후보 순위는 등장 수 내림차순 및 안정 ID 순입니다. 시대당 방문 예산 {bounded.visit_limit:,}, "
        f"후보 최대 {bounded.result_limit}개. 전체 방문 예산 200,000회 · 최대 40시대. "
        "관계는 유사도 내림차순, 동률은 시대와 조합 ID 순입니다."
    )
    st.caption(
        "원을 선택하면 해당 시대의 유형을, 마름모를 선택하면 두 유형 사이의 구성 유사성과 차이를 확인할 수 있습니다. "
        "연결선은 역사적 영향 관계를 의미하지 않습니다."
    )
    st.caption(
        "관계 방향은 시대의 선후를 나타냅니다. 탐색에서 후보가 발견되지 않은 시대에도 그 유형이 존재할 수 있습니다."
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
    by_edge = {
        f"e:{node_ids[edge.earlier]}:{node_ids[edge.later]}": edge for edge in eligible
    }
    by_node = {key: node for node, key in node_ids.items()}
    name = "evolution"
    previous_selection = state.selection.get(name)
    selected = retain_selection(state.selection, name, by_node.keys() | by_edge.keys())
    if previous_selection and selected is None:
        st.info(
            "현재 조건에서 선택한 후보 또는 관계를 표시할 수 없어 선택을 해제했습니다."
        )
    edge_ids = list(by_edge)[: state.edge_limit]
    promoted = selected in by_edge and selected not in edge_ids
    if promoted:
        edge_ids[-1] = selected
    st.caption(
        f"비교 가능한 쌍 {relations.pairs:,} · 양의 유사도 {relations.positive:,} · "
        f"조건 충족 {total:,} · 표시 {len(edge_ids):,} · 차트 생략 {total - len(edge_ids):,}"
    )
    if promoted:
        st.caption("선택한 관계 1개를 표시 한도 안에 우선 포함했습니다.")
    selected_edge = by_edge.get(selected)
    selected_node = by_node.get(selected)
    highlighted = {selected_node} if selected_node else set()
    if selected_edge:
        highlighted.update((selected_edge.earlier, selected_edge.later))
    theme = st.context.theme.type or "light"
    figure = go.Figure()
    groups = {}
    for key in edge_ids:
        edge = by_edge[key]
        active = key == selected or selected_node in (edge.earlier, edge.later)
        style = (2.5, 1.0) if active else (1, 0.12 if selected else 0.35)
        groups.setdefault((edge.similarity == 1, style), []).append((key, edge))

    for persistent, label, color in (
        (True, "동일 조합 지속", EVOLUTION_PERSISTENCE[theme]),
        (False, "구성 변화", EVOLUTION_CHANGE[theme]),
    ):
        centers = []
        for (same, (width, opacity)), group in sorted(groups.items()):
            if same != persistent:
                continue
            x, y = [], []
            for key, edge in group:
                left, right = edge.earlier[0], edge.later[0]
                low, high = nodes[edge.earlier][0], nodes[edge.later][0]
                x.extend((left, right, None))
                y.extend((low, high, None))
                centers.append(
                    ((left + right) / 2, (low + high) / 2, key, str(edge.similarity))
                )
            figure.add_scatter(
                x=x,
                y=y,
                mode="lines",
                name=label,
                legendgroup=label,
                line=dict(color=color, width=width),
                opacity=opacity,
                hoverinfo="skip",
                showlegend=False,
            )
        centers.sort(key=lambda point: point[2] == selected)
        figure.add_scatter(
            x=[point[0] for point in centers] or [None],
            y=[point[1] for point in centers] or [None],
            mode="markers",
            name=label,
            customdata=[point[2] for point in centers],
            text=[point[3] for point in centers],
            hovertemplate="구성 유사도 %{text}<extra></extra>",
            marker=dict(
                color=color,
                symbol="diamond",
                size=[18 if point[2] == selected else 13 for point in centers] or 13,
                line=dict(
                    width=[2 if point[2] == selected else 0 for point in centers],
                    color=SELECTION_OUTLINE[theme],
                ),
            ),
            legendgroup=label,
        )
    figure.add_scatter(
        x=[node[0] for node in nodes],
        y=[value[0] for value in nodes.values()],
        mode="markers",
        name="유형 후보",
        legendrank=0,
        customdata=list(node_ids.values()),
        text=[escape(_combo(catalog, node[1])) for node in nodes],
        hovertemplate="%{text}<extra></extra>",
        marker=dict(
            color=EVOLUTION_CANDIDATE[theme],
            size=[18 if node in highlighted else 13 for node in nodes],
            line=dict(
                width=[2 if node in highlighted else 0 for node in nodes],
                color=SELECTION_OUTLINE[theme],
            ),
        ),
    )
    figure.update_xaxes(
        tickvals=list(eras), ticktext=[era.label for era in eras.values()]
    )
    figure.update_yaxes(showticklabels=False)
    figure.update_layout(
        legend=dict(
            orientation="h", x=0, y=1.02, yanchor="bottom", itemsizing="constant"
        ),
    )
    with st.container(key="ta_analysis_three_evolution_types"):
        chart, detail, listing = st.columns(3)
        with chart:
            _chart(
                figure,
                state,
                name,
                validate,
                revision=str(cached[0]),
                selectable=by_node.keys() | set(edge_ids),
            )
        with detail:
            st.markdown("#### 선택 정보")
            chosen = ()
            if selected in by_node:
                chosen = (by_node[selected],)
            elif selected in by_edge:
                edge = by_edge[selected]
                st.caption("동일 조합 지속" if edge.similarity == 1 else "구성 변화")
                st.markdown(f"## {float(edge.similarity):.1%}")
                st.caption(f"구성 유사도 · 정확한 비율 {edge.similarity}")
                for side, node in (("이전", edge.earlier), ("이후", edge.later)):
                    st.write(
                        f"{side} · {eras[node[0]].label} · {_combo(catalog, node[1])}"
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
            if len(chosen) == 2:
                side = st.radio(
                    "전달할 관계의 한쪽 조합",
                    ("이전", "이후"),
                    index=None,
                    key=f"d6_side_{selected}",
                )
                transfer_node = {"이전": chosen[0], "이후": chosen[1]}.get(side)
            else:
                transfer_node = chosen[0] if chosen else None
            for index, node in enumerate(chosen):
                era = eras[node[0]]
                candidate = nodes[node][1]
                st.write(f"{era.label} · {_combo(catalog, node[1])}")
                st.caption(
                    f"{candidate.count:,}/{len(era.members):,}명 · 등장 비율 {candidate.support:.1%} · lift {candidate.lift:.2f} · "
                    f"{candidate.work_count}작품 · 최대 작품 편중 {candidate.max_work_share:.1%}"
                )
                members = dataset.matching_characters(node[1], scope=era.members)
                _evidence(
                    dataset, workspace, catalog, members, f"node_{index}", validate
                )
                if node == transfer_node:
                    _send_era_conditions(
                        dataset,
                        workspace,
                        state,
                        era.members,
                        node[1],
                        f"{era.start}–{era.end}년",
                        f"evolution_{index}",
                    )
        with listing:
            st.markdown("#### 유형 탐색")
            kind = st.segmented_control(
                "목록", ("후보", "관계"), default=state.row_kind, key="d6_rows"
            )
            state.row_kind = kind or state.row_kind
            if state.row_kind == "관계":
                st.markdown("**시대 간 관계**")
                st.caption("연결 조건을 충족한 전체 관계를 탐색할 수 있습니다.")
                labels = [
                    (
                        key,
                        f"{eras[edge.earlier[0]].label} {_combo(catalog, edge.earlier[1])} → "
                        f"{eras[edge.later[0]].label} {_combo(catalog, edge.later[1])}",
                        edge.similarity,
                    )
                    for key, edge in by_edge.items()
                ]
            else:
                st.markdown("**시대별 유형 후보**")
                labels = [
                    (
                        key,
                        f"{eras[node[0]].label} · {_combo(catalog, node[1])}",
                        nodes[node][1].count,
                    )
                    for node, key in node_ids.items()
                ]
            _evolution_list(labels, state.row_kind, workspace, state)
    if not nodes:
        st.info("탐색 조건을 충족한 후보가 없습니다.")


def _evolution_list(rows, kind, workspace, state):
    name = "d6_edge_rows" if kind == "관계" else "d6_node_rows"
    query = (
        st.text_input(
            "목록 검색",
            value=state.list_queries.get(name, ""),
            key=f"{name}_query",
            placeholder="시대 또는 조합 검색",
            on_change=workspace.tabs.__setitem__,
            args=(name, 1),
        )
        .casefold()
        .strip()
    )
    state.list_queries[name] = query
    metric = "구성 유사도" if kind == "관계" else "등장 수"
    choices = (
        "기본 순서",
        f"{metric} 높은 순",
        f"{metric} 낮은 순",
        "이름 오름차순",
        "이름 내림차순",
    )
    sort = st.selectbox(
        "정렬",
        choices,
        index=choices.index(state.list_sorts.get(name, choices[0])),
        key=f"{name}_sort",
        on_change=workspace.tabs.__setitem__,
        args=(name, 1),
    )
    state.list_sorts[name] = sort
    filtered = [row for row in rows if query in row[1].casefold()]
    if sort != "기본 순서":
        alphabetical = sort.startswith("이름")
        filtered.sort(key=lambda row: row[0])
        filtered.sort(
            key=lambda row: row[1].casefold() if alphabetical else row[2],
            reverse=sort.endswith(("높은 순", "내림차순")),
        )
    st.caption(f"검색 {len(filtered):,}건 / 전체 {len(rows):,}건")
    page, current, pages = page_slice(filtered, workspace.tabs, name, 8)
    with st.container(
        key=f"ta_d6_list_{name}", height=420 if page else "content", border=False
    ):
        for key, label, value in page:
            active = state.selection.get("evolution") == key
            metric_label = f"{float(value):.1%}" if kind == "관계" else f"{value:,}명"
            st.button(
                f"{'✓ ' if active else ''}{label} · {metric_label}",
                key=f"d6_row_{key}",
                type="primary" if active else "secondary",
                on_click=toggle_selection,
                args=(state.selection, "evolution", key),
                width="stretch",
            )
    if not filtered:
        st.caption("표시할 항목이 없습니다.")
    render_page_numbers(workspace.tabs, name, current, pages, "bottom")
