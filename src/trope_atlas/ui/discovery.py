from dataclasses import dataclass
from functools import partial
from itertools import combinations

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from trope_atlas.analysis import (
    AnalysisFilters,
    FrequentPair,
    analyze_association,
)
from trope_atlas.analysis.candidates import (
    ECLAT_VERSION,
    CandidateResult,
    CandidateSettings,
    analyze_candidates,
    equivalent_candidates,
    work_distribution,
)
from trope_atlas.analysis.frequent_pairs import FrequentPairsResult
from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import Dataset
from trope_atlas.ui.analysis_filters import work_labels
from trope_atlas.ui.explorer import render_evidence, render_expansion, validate_panel
from trope_atlas.ui.labels import trope_label
from trope_atlas.ui.portal import ANALYSIS, DISCOVERY, ERAS, MAP, available_route
from trope_atlas.ui.resources import CANDIDATE_GUIDANCE, LIFT, MEDIA, SUPPORT
from trope_atlas.ui.result_table import (
    ordered_rows,
    render_selectable_results,
    retain_selection,
)
from trope_atlas.ui.theme import GRAPH_SECONDARY, PRIMARY
from trope_atlas.ui.workspace import Conditions, Workspace
from trope_atlas.visualization.network import (
    DEFAULT_RELATION_LIMIT,
    MAX_RELATION_LIMIT,
    build_network,
    layout_positions,
    network_figure,
)

_RESULT = "discovery_result"
_RELATIONS = "dg_active_relationships"
_GRAPH_LAYOUTS = "dg_network_layouts"
_GRAPH_LIMIT = "discovery_graph_limit"
_GRAPH_METRIC = "discovery_graph_metric"
_AUTO = "automatic_relationship"
_GRAPH_WIDGET = "dg_graph_automatic_relationship"


@dataclass(frozen=True)
class AppliedSearch:
    key: tuple
    filters: AnalysisFilters
    scope: frozenset[str] | None
    settings: CandidateSettings
    result: CandidateResult


def reset_discovery() -> None:
    for key in (
        _RESULT,
        _GRAPH_LIMIT,
        _GRAPH_METRIC,
        _RELATIONS,
        _GRAPH_LAYOUTS,
    ):
        st.session_state.pop(key, None)


def _pair_id(dataset, pair) -> tuple[str, str]:
    a, b = sorted(
        (dataset.stable_trope_id(pair.trope_a), dataset.stable_trope_id(pair.trope_b))
    )
    return a, b


def _relationship_state(name, context):
    states = st.session_state.setdefault(_RELATIONS, {})
    cached = states.get(name)
    if cached is None or cached[0] != context:
        cached = states[name] = (context, {})
    return cached[1]


def _automatic_values(settings):
    return {
        "dg_candidate_size": "전체" if len(settings.sizes) > 1 else settings.sizes[0],
        "dg_candidate_minimum": settings.min_count,
        "discovery_support": settings.min_support * 100,
        "dg_minimum_lift": settings.min_lift,
        "dg_candidate_works": settings.min_works,
        "dg_candidate_top": settings.trope_limit,
        "dg_candidate_cap": settings.result_limit,
    }


def _restore_automatic_settings(settings):
    st.session_state.update(_automatic_values(settings))


def render_automatic_controls() -> tuple[CandidateSettings, bool]:
    cached = st.session_state.get(_RESULT)
    defaults = CandidateSettings()
    if cached is not None:
        for key, value in _automatic_values(cached.settings).items():
            st.session_state.setdefault(key, value)
    sizes = st.selectbox("조합 크기", ("전체", 2, 3, 4), key="dg_candidate_size")
    count, support, lift, works = st.columns(4)
    with st.expander("자동 탐색 세부 설정"):
        top, cap = st.columns(2)
        trope_limit = top.number_input(
            "탐색 트로프 상한", 2, 160, defaults.trope_limit, key="dg_candidate_top"
        )
        result_limit = cap.number_input(
            "반환 후보 상한", 15, 5000, defaults.result_limit, key="dg_candidate_cap"
        )
    settings = CandidateSettings(
        sizes=defaults.sizes if sizes == "전체" else (sizes,),
        min_count=count.number_input(
            "최소 등장 캐릭터 수",
            1,
            value=defaults.min_count,
            step=1,
            key="dg_candidate_minimum",
        ),
        min_support=support.number_input(
            f"최소 {SUPPORT} (%)",
            0.0,
            100.0,
            0.1,
            step=0.01,
            key="discovery_support",
        )
        / 100,
        min_lift=lift.number_input(
            "최소 연관성(lift)",
            0.0,
            value=defaults.min_lift,
            step=0.05,
            key="dg_minimum_lift",
        ),
        min_works=works.number_input(
            "최소 작품 수",
            1,
            value=defaults.min_works,
            step=1,
            key="dg_candidate_works",
        ),
        trope_limit=trope_limit,
        result_limit=result_limit,
    )
    if cached is not None and settings != cached.settings:
        st.button(
            "자동 탐색 설정 편집 취소",
            on_click=_restore_automatic_settings,
            args=(cached.settings,),
        )
    return settings, st.button("빈발 조합 탐색", key="discovery_run", type="primary")


def render_discovery(
    dataset: Dataset,
    filters: AnalysisFilters,
    scope: frozenset[str] | None,
    *,
    analysis: StoreAnalysis | None = None,
    workspace: Workspace,
    mode: str,
    selected: tuple[str, ...],
    automatic: tuple[CandidateSettings, bool] | None = None,
    open_character=None,
) -> None:
    if mode == "수동 조합 탐색":
        _render_manual(
            dataset, filters, scope, selected, analysis, workspace, open_character
        )
        return
    assert automatic is not None
    settings, requested = automatic
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    st.subheader("빈발 트로프 조합 결과")
    st.caption(
        "유형 후보는 함께 등장한 조합입니다. 확정 유형·통계적 유의성·인과를 뜻하지 않습니다."
    )
    cached = st.session_state.get(_RESULT)
    identity = (ECLAT_VERSION, workspace.fingerprint)
    if cached is not None and cached.key[:2] != identity:
        reset_discovery()
        cached = None
    if requested:
        keys = dataset.characters if scope is None else scope
        key = (
            *identity,
            tuple(sorted(dataset.characters[item].internal_id for item in keys)),
            settings,
        )
        if cached is not None and cached.key == key:
            cached = AppliedSearch(key, filters, scope, settings, cached.result)
        else:
            st.session_state.pop(_RESULT, None)
            with st.spinner("빈발 트로프 조합을 계산하는 중…"):
                result = analyze_candidates(dataset, scope=scope, settings=settings)
                validate_panel(validate)
            cached = AppliedSearch(key, filters, scope, settings, result)
            workspace.tabs[_AUTO] = 1
        st.session_state[_RESULT] = cached
    if cached is None:
        st.caption("빈발 조합 탐색 버튼을 눌러 계산하세요.")
        return
    if cached.settings != settings:
        st.info("미적용 자동 탐색 설정이 있습니다. 마지막 실행 결과를 표시합니다.")
    _render_automatic_results(dataset, workspace, cached, validate, open_character)


def current_candidate_search(workspace):
    cached = st.session_state.get(_RESULT)
    if cached is not None and cached.key[:2] == (ECLAT_VERSION, workspace.fingerprint):
        return cached
    return None


def _candidate_label(dataset, keys):
    return " + ".join(trope_label(dataset, key) for key in keys)


@st.fragment
def _render_automatic_results(dataset, workspace, applied, validate, open_character):
    validate_panel(validate)
    settings, result = applied.settings, applied.result
    rows = result.candidates
    st.caption(CANDIDATE_GUIDANCE)
    sizes = ", ".join(map(str, settings.sizes))
    st.caption(
        f"실행 조건 · 조합 크기 {sizes} · 최소 {settings.min_count:,}명 · "
        f"{SUPPORT} {settings.min_support:.2%} · {LIFT} {settings.min_lift:g} · 작품 {settings.min_works:,}개"
    )
    st.caption(
        f"탐색 대상 {len(result.searched_tropes):,}/{result.available_tropes:,}개 트로프 "
        f"(상위 {settings.trope_limit:,}개 제한) · 접두 조합 검사 {result.visited:,}건 "
        f"· 가지치기 {result.pruned:,}건"
    )
    if not result.complete:
        st.warning(
            f"탐색 예산 {settings.visit_limit:,}건에 도달했습니다. 안정 ID 순으로 "
            f"'{_candidate_label(dataset, result.last_visited)}' 접두 조합까지 검사했습니다. "
            "후보 수와 순위는 검사한 범위에 한정됩니다."
        )
    else:
        st.caption("설정한 트로프 범위 내 탐색 완료")
    st.caption(
        f"{'검사 범위에서' if not result.complete else '탐색 조건을'} 충족한 후보 "
        f"{result.matched:,}개 · 표시 {len(rows):,}개"
        f"{f' (등장 수 순 상한 {settings.result_limit:,}개)' if result.matched > len(rows) else ''}"
    )
    if not rows:
        st.info("현재 범위와 조건에 해당하는 트로프 조합이 없습니다.")
        return
    relationship = _relationship_state(_AUTO, applied.key)
    labels = {key: trope_label(dataset, key) for key in result.searched_tropes}

    def label(candidate):
        return " + ".join(labels[key] for key in candidate.tropes)

    focus = workspace.candidate_focus
    workspace.candidate_focus = None
    columns = (
        ("조합", lambda row: label(row).casefold(), False),
        ("캐릭터 수", lambda row: row.count, True),
        ("작품 수", lambda row: row.work_count, True),
        (SUPPORT, lambda row: row.support, True),
        (LIFT, lambda row: row.lift, True),
    )
    if focus in {row.tropes for row in rows}:
        ordered = ordered_rows(
            rows, columns, lambda row: row.tropes, workspace.sorts.get(_AUTO)
        )
        workspace.tabs[_AUTO] = (
            next(i for i, row in enumerate(ordered) if row.tropes == focus) // 15 + 1
        )
        relationship[_AUTO] = focus
    active = render_selectable_results(
        rows,
        columns,
        lambda row: row.tropes,
        lambda row: (
            label(row),
            row.count,
            row.work_count,
            f"{row.support:.2%}",
            f"{row.lift:.3f}",
        ),
        name=_AUTO,
        size=15,
        sorts=workspace.sorts,
        pages=workspace.tabs,
        selections=relationship,
        widths=(44, 14, 12, 14, 16),
    )
    if relationship.get("candidate") != active:
        relationship["candidate"] = active
        relationship.pop("automatic_pair", None)
    selected = next((row for row in rows if row.tropes == active), None)
    evidence_keys = _render_candidate_network(
        dataset, workspace, applied, relationship, selected, validate
    )
    if evidence_keys:
        render_evidence(
            dataset,
            evidence_keys,
            applied.filters,
            applied.scope,
            name="automatic_evidence",
            open_character=open_character,
            validate=validate,
        )
    validate_panel(validate)


def _project_pairs(rows, active):
    pairs = dict.fromkeys(combinations(active or (), 2))
    for row in rows:
        pairs.update(dict.fromkeys(combinations(row.tropes, 2)))
    return tuple(pairs)


def _select_graph_edge(relationship, allowed, name, widget):
    selection = st.session_state[widget]["selection"]
    for point in selection["points"]:
        payload = point.get("customdata")
        if isinstance(payload, list) and tuple(payload) in allowed:
            relationship[name] = tuple(payload)
            relationship["reveal_pair"] = tuple(payload)
            return


def _render_candidate_network(
    dataset, workspace, applied, relationship, candidate, validate
):
    st.subheader("트로프 관계망")
    active = relationship.get("candidate") or ()
    keys = _project_pairs(applied.result.candidates, active)
    maximum = min(MAX_RELATION_LIMIT, len(keys))
    columns = st.columns(2)
    current = st.session_state.get(_GRAPH_LIMIT)
    if current is not None and current > maximum:
        st.session_state[_GRAPH_LIMIT] = maximum
    limit = columns[0].number_input(
        "표시할 관계 수",
        1,
        maximum,
        min(DEFAULT_RELATION_LIMIT, maximum),
        step=1,
        key=_GRAPH_LIMIT,
        disabled=maximum == 1,
    )
    metric = columns[1].radio(
        "연결선 굵기",
        ("Count", "Lift"),
        format_func={"Count": "동시 등장 수", "Lift": LIFT}.__getitem__,
        key=_GRAPH_METRIC,
    )
    shown = keys[:limit]
    selected_edge = relationship.get("automatic_pair")
    table_keys = (
        tuple(dict.fromkeys((*shown, selected_edge))) if selected_edge else shown
    )
    pair_stats = relationship.setdefault("pair_statistics", {})
    shape = (table_keys, active)
    saved = relationship.get("graph")
    if saved is None or saved[0] != shape:
        pairs = []
        for a, b in table_keys:
            pair_key = (a, b)
            if pair_key not in pair_stats:
                pair_stats[pair_key] = analyze_association(
                    dataset, a, b, scope=applied.scope
                )
            stats = pair_stats[pair_key]
            pairs.append(
                FrequentPair(
                    a,
                    b,
                    stats.count_a,
                    stats.count_b,
                    stats.cooccurrence_count,
                    stats.support,
                    stats.lift,
                )
            )
        graph, _ = build_network(
            FrequentPairsResult(applied.result.population, len(keys), tuple(pairs)),
            limit,
        )
        for key in active:
            graph.add_node(
                key,
                frequency=len(dataset.matching_characters((key,), scope=applied.scope)),
            )
        saved = relationship["graph"] = (
            shape,
            graph,
            layout_positions(graph),
            tuple(pairs),
        )
    with st.expander("표에서 개별 쌍 선택"):
        selected_edge = _render_relationship_rows(
            dataset,
            saved[3],
            applied.scope,
            workspace,
            "automatic_pair",
            relationship,
            reveal=relationship.pop("reveal_pair", None),
        )
    figure = network_figure(
        saved[1],
        metric,
        label=partial(trope_label, dataset),
        positions=saved[2],
        node_color=GRAPH_SECONDARY[st.context.theme.type or "light"],
        highlight=frozenset(selected_edge or active) or None,
        highlight_color=PRIMARY[st.context.theme.type or "light"],
        selectable_edges=True,
    )
    # The revision depends on topology, not the active pair or line metric.
    figure.update_layout(
        height=480, uirevision=str((shown, active)), clickmode="event+select"
    )
    st.caption(
        f"연결선 굵기 · {'동시 등장 수' if metric == 'Count' else LIFT} / "
        "선의 색과 형태 · lift 구간 / 노드 크기 · 등장 캐릭터 수"
    )
    if len(keys) > limit:
        st.caption(
            f"반환 후보의 쌍 관계 {len(keys):,}개 중 {limit:,}개 표시 · {len(keys) - limit:,}개 생략"
        )
    with st.container(key=f"ta_analysis_two_discovery_{_AUTO}"):
        chart, inspector = st.columns((3, 1))
        with chart:
            st.plotly_chart(
                figure,
                key=_GRAPH_WIDGET,
                on_select=partial(
                    _select_graph_edge,
                    relationship,
                    shown,
                    "automatic_pair",
                    _GRAPH_WIDGET,
                ),
                selection_mode="points",
                config={"scrollZoom": True, "displaylogo": False},
            )
            if st.button("차트 확대", key=f"dg_enlarge_{_AUTO}"):
                _enlarge_network(figure, _AUTO, validate)
        with inspector, st.container(border=True, key=f"ta_inspector_{_AUTO}"):
            if selected_edge is None and candidate is None:
                st.subheader("선택 정보")
                st.caption("후보 행이나 개별 쌍을 선택하세요.")
                return None
            if selected_edge is not None and selected_edge not in shown:
                st.caption("선택된 쌍은 현재 관계망 표시 범위 밖에 있습니다.")
            keys = selected_edge or candidate.tropes
            _render_candidate_details(
                dataset,
                workspace,
                applied,
                keys,
                candidate=None if selected_edge else candidate,
                pair_stats=pair_stats.get(selected_edge),
            )
    return keys


def _render_candidate_details(
    dataset, workspace, applied, keys, *, candidate, pair_stats
):
    filters, scope = applied.filters, applied.scope
    pair = candidate is None
    members = dataset.matching_characters(keys, scope=scope)
    distribution = work_distribution(dataset, members)
    st.subheader("선택된 개별 쌍" if pair else "선택된 후보 · 전체 AND")
    st.write(_candidate_label(dataset, keys))
    stats = pair_stats if pair else candidate
    st.caption(
        f"N={applied.result.population:,} · 동시 등장 {len(members):,}명 · "
        f"{SUPPORT} {stats.support:.2%} · 기대 {stats.expected:.4g}명 · {LIFT} {stats.lift:.3f} · "
        f"작품 {len(distribution):,}개 · 최대 편중 {max(distribution.values()) / len(members):.2%}"
    )
    if candidate is not None:
        equivalents = equivalent_candidates(
            dataset, candidate, applied.result.candidates, scope
        )
        with st.expander(
            f"일치 캐릭터가 같은 조합의 포함 관계 · {len(equivalents):,}개"
        ):
            st.caption(
                "반환된 후보 중 서로 포함 관계이며 일치 캐릭터가 모두 같은 조합입니다."
            )
            for row in equivalents:
                st.write(_candidate_label(dataset, row.tropes))
    with st.expander("작품별 등장 분포"):
        labels = work_labels(dataset, distribution)
        with st.container(
            height=320 if len(distribution) > 8 else "content", border=False
        ):
            st.table(
                [
                    {"작품": labels[key], "캐릭터 수": distribution[key]}
                    for key in sorted(
                        distribution, key=lambda key: (-distribution[key], key)
                    )
                ]
            )
    if pair:
        st.caption("조건을 전달하면 선택한 개별 쌍이 적용됩니다.")
    action, manual = st.columns(2)
    target = None
    if action.button(
        "연관성 분석에 적용", key=f"dg_apply_{_AUTO}", disabled=len(keys) != 2
    ):
        target = ANALYSIS
    if manual.button("수동 조합 탐색으로 전달", key="dg_candidate_send_manual"):
        target = DISCOVERY
    scope_name = "선택한 쌍" if pair else "전체 조합"
    if st.button(f"{scope_name}을 분포도로 전달", key="d5_auto_transfer"):
        target = MAP
    if available_route(ERAS) == ERAS and st.button(
        f"{scope_name}을 시대별 탐색으로 전달", key="d6_auto_transfer"
    ):
        target = ERAS
    if target is not None:
        workspace.transfer = Conditions(filters, keys)
        workspace.transfer_target = target
        workspace.transfer_context = (
            "선택한 개별 쌍의 AND를 전달합니다."
            if pair
            else "선택한 후보의 전체 AND를 전달합니다."
        )
        st.rerun()


def _render_relationship_rows(
    dataset, pairs, scope, workspace, name, selection, *, reveal=None
):
    def identity(pair):
        return _pair_id(dataset, pair)

    counts = {identity(pair): _pair_work_count(dataset, pair, scope) for pair in pairs}

    def label(pair):
        return " + ".join(trope_label(dataset, key) for key in identity(pair))

    columns = (
        ("조합", lambda pair: label(pair).casefold(), False),
        ("캐릭터 수", lambda pair: pair.cooccurrence_count, True),
        ("작품 수", lambda pair: counts[identity(pair)], True),
        (SUPPORT, lambda pair: pair.support, True),
        (LIFT, lambda pair: pair.lift, True),
    )
    if reveal is not None:
        ordered = ordered_rows(pairs, columns, identity, workspace.sorts.get(name))
        for index, pair in enumerate(ordered):
            if identity(pair) == reveal:
                workspace.tabs[name] = index // 15 + 1
                break
    return render_selectable_results(
        pairs,
        columns,
        identity,
        lambda pair: (
            label(pair),
            pair.cooccurrence_count,
            counts[identity(pair)],
            f"{pair.support:.2%}",
            f"{pair.lift:.3f}",
        ),
        name=name,
        size=15,
        sorts=workspace.sorts,
        pages=workspace.tabs,
        selections=selection,
        widths=(44, 14, 12, 14, 16),
    )


def _render_network(
    dataset,
    graph,
    pairs,
    shown,
    active,
    filters,
    scope,
    workspace,
    *,
    name,
    selection,
    metric="Count",
    analysis=None,
    limit=None,
):
    selected = next((pair for pair in pairs if _pair_id(dataset, pair) == active), None)
    visible = active is not None and any(
        _pair_id(dataset, pair) == active for pair in shown
    )
    legend = "동시 등장 수" if metric == "Count" else LIFT
    st.caption(
        f"연결선 굵기 · {legend} / 노드 크기 · 등장 캐릭터 수 / 선택 관계 · 선과 양 끝 노드 강조"
    )
    with st.container(key=f"ta_analysis_two_discovery_{name}"):
        chart, inspector = st.columns((3, 1))
        with chart:
            layouts = st.session_state.setdefault(_GRAPH_LAYOUTS, {})
            shape = (
                workspace.fingerprint,
                filters,
                tuple(graph.nodes),
                tuple(graph.edges),
            )
            saved = layouts.get(name)
            if saved is None or saved[0] != shape:
                positions = (
                    analysis.positions(graph, filters=filters, limit=limit)
                    if analysis is not None and limit is not None
                    else layout_positions(graph)
                )
                layouts[name] = (shape, positions)
            figure = network_figure(
                graph,
                metric,
                label=partial(trope_label, dataset),
                node_color=GRAPH_SECONDARY[st.context.theme.type or "light"],
                highlight=frozenset(active) if visible else None,
                highlight_color=PRIMARY[st.context.theme.type or "light"],
                positions=layouts[name][1],
                selectable_edges=True,
            )
            figure.update_layout(
                height=480, uirevision=str(shape), clickmode="event+select"
            )
            widget = f"dg_graph_{name}"
            st.plotly_chart(
                figure,
                key=widget,
                on_select=partial(
                    _select_graph_edge,
                    selection,
                    tuple(_pair_id(dataset, pair) for pair in shown),
                    name,
                    widget,
                ),
                selection_mode="points",
                config={"scrollZoom": True, "displaylogo": False},
            )
            if st.button("차트 확대", key=f"dg_enlarge_{name}"):
                _enlarge_network(
                    figure,
                    name,
                    analysis.validate
                    if analysis
                    else dataset.require_current_permission,
                )
        with inspector, st.container(border=True, key=f"ta_inspector_{name}"):
            st.subheader("선택된 관계")
            if selected is None:
                st.caption("결과 목록에서 관계를 선택하세요.")
            else:
                for key in active:
                    st.write(trope_label(dataset, key))
                st.caption(f"{LIFT} {selected.lift:.3f}")
                st.caption(f"동시 등장 {selected.cooccurrence_count:,}명")
                st.caption(f"작품 수 {_pair_work_count(dataset, selected, scope):,}개")
                st.caption(f"{SUPPORT} {selected.support:.2%}")
                if not visible:
                    st.caption("현재 관계망 표시 범위에 포함되지 않은 관계입니다.")
            population = len(dataset.characters) if scope is None else len(scope)
            works = filters.work_keys
            work_scope = "전체" if works is None else f"{len(works):,}개"
            st.caption(
                f"적용 범위 · {MEDIA[filters.medium]} · 작품 {work_scope} · N={population:,}"
            )
            if st.button(
                "연관성 분석에 적용",
                key=f"dg_apply_{name}",
                disabled=selected is None,
            ):
                workspace.transfer = Conditions(filters, active)
                st.rerun()


def _pair_work_count(dataset: Dataset, pair: FrequentPair, scope) -> int:
    members = dataset.trope_postings(pair.trope_a) & dataset.trope_postings(
        pair.trope_b
    )
    if scope is not None:
        members &= scope
    return len({dataset.characters[member].work_key for member in members})


@st.fragment
def _render_manual(
    dataset, filters, scope, selected, analysis, workspace, open_character
) -> None:
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate_panel(validate)
    summary = st.container()
    evidence = st.container()
    if not selected:
        st.info("트로프를 선택하고 분석 실행을 누르세요.")
        return
    st.subheader("두 트로프씩 비교한 관계망")
    name = "manual_relationship"
    context = (workspace.fingerprint, filters, selected)
    cache = st.session_state.get("dg_manual_network")
    if cache is None or cache[0] != context:
        graph = nx.Graph()
        pairs = []
        for a, b in combinations(selected, 2):
            result = (
                analysis.association(a, b, filters=filters)
                if analysis
                else analyze_association(dataset, a, b, scope=scope)
            )
            if result.lift is not None:
                pair = FrequentPair(
                    a,
                    b,
                    result.count_a,
                    result.count_b,
                    result.cooccurrence_count,
                    result.support,
                    result.lift,
                )
                pairs.append(pair)
                graph.add_node(a, frequency=result.count_a)
                graph.add_node(b, frequency=result.count_b)
                graph.add_edge(a, b, pair=pair)
        cache = st.session_state["dg_manual_network"] = (context, graph, tuple(pairs))
    _, graph, pairs = cache
    selection = _relationship_state(name, context)
    if pairs:
        st.caption("각 연결선은 해당 두 트로프만 기준으로 계산합니다.")
        active = _render_relationship_rows(
            dataset,
            pairs,
            scope,
            workspace,
            name,
            selection,
            reveal=selection.pop("reveal_pair", None),
        )
        _render_network(
            dataset,
            graph,
            pairs,
            pairs,
            active,
            filters,
            scope,
            workspace,
            name=name,
            selection=selection,
        )
    else:
        retain_selection(selection, name, ())
        st.caption("연관성을 표시할 수 있는 트로프 쌍을 선택하세요.")
    render_expansion(
        dataset,
        selected,
        list(dataset.trope_id_to_characters),
        filters,
        scope,
        analysis=analysis,
        allow_add=False,
        candidate_limit=15,
        draft_widget="dg_manual_tropes",
        draft_limit=10,
        summary=summary,
    )
    with evidence:
        render_evidence(
            dataset,
            selected,
            filters,
            scope,
            name="manual_evidence",
            open_character=open_character,
            validate=validate,
        )
    if st.button("분포도로 조건 전달", key="d5_manual_transfer"):
        workspace.transfer = Conditions(filters, selected)
        workspace.transfer_target = MAP
        st.rerun()
    if available_route(ERAS) == ERAS and st.button(
        "시대별 탐색으로 조건 전달", key="d6_manual_transfer"
    ):
        workspace.transfer = Conditions(filters, selected)
        workspace.transfer_target = ERAS
        st.rerun()
    validate_panel(validate)


@st.dialog("차트 확대", width="large")
def _enlarge_network(figure, name, validate) -> None:
    validate_panel(validate)
    with st.container(key="ta_enlarged_network"):
        figure = go.Figure(figure).update_layout(
            height=None, autosize=True, margin=dict(l=20, r=20, t=40, b=20)
        )
        st.plotly_chart(
            figure,
            height="stretch",
            key=f"dg_large_network_{name}",
            config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True},
        )
    st.caption(
        "확대 화면에서는 보기와 이동을 지원합니다. 항목은 원래 차트나 목록에서 선택하세요."
    )
    validate_panel(validate)
