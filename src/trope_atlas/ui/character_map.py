"""D5 distribution views for the currently authorized dataset."""

from dataclasses import dataclass, field
from hashlib import sha256
from html import escape

import plotly.graph_objects as go
import streamlit as st

from trope_atlas.analysis.character_map import (
    SEED,
    TSNE_LIMIT,
    AxisGroup,
    CharacterVectors,
    Embedding,
)
from trope_atlas.analysis.filters import AnalysisFilters
from trope_atlas.data.demo import DEMO_V2_SOURCE

from .browse import open_detail
from .resources import MEDIA
from .workspace import Conditions, Workspace

MAP = "캐릭터 분포도"
HIGHLIGHT, DISPLAY, POPULATION = "강조", "표시만 제한", "분석 범위"
EXAMPLE = (
    ("Justice Driven", "Sense of Duty", "Strict Enforcement"),
    ("Enjoyment of Combat", "Violent Resolution", "Risk Taking"),
)


@dataclass(frozen=True, slots=True)
class MapConditions:
    filters: AnalysisFilters = AnalysisFilters()
    tropes: tuple[str, ...] = ()
    mode: str = HIGHLIGHT


@dataclass(slots=True)
class MapState:
    vectors: CharacterVectors
    conditions: MapConditions = MapConditions()
    draft: dict = field(default_factory=dict)
    axes: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())
    names: tuple[str, str] = ("", "")
    map_cache: tuple[tuple, Embedding] | None = None
    subset_cache: tuple[tuple, Embedding] | None = None
    axis_cache: tuple[tuple, tuple[AxisGroup, ...]] | None = None
    selections: dict = field(default_factory=dict)
    show_zero: bool = False
    projection: str = "UMAP"
    tab: str = "전체 캐릭터 지도"


def _remember(target, key, widget):
    target[key] = st.session_state[widget]


def _remember_attr(state, attr, widget):
    setattr(state, attr, st.session_state[widget])


def _select(label, options, target, key, *, format_func=str):
    widget = f"d5_{key}"
    current = target.get(key)
    if current not in options:
        current = None
        target.pop(key, None)
    st.session_state[widget] = current
    return st.selectbox(
        label,
        options,
        index=None,
        key=widget,
        format_func=format_func,
        placeholder="항목을 선택하세요",
        on_change=_remember,
        args=(target, key, widget),
    )


def _set_draft(target, conditions):
    target.update(
        medium=conditions.filters.medium,
        works=list(conditions.filters.work_keys or ()),
        all_works=conditions.filters.work_keys is None,
        tropes=list(conditions.tropes),
        mode=conditions.mode,
    )
    for name, value in target.items():
        st.session_state[f"d5_cond_{name}"] = value


def _conditions(state, catalog):
    if not state.draft:
        _set_draft(state.draft, state.conditions)
    with st.expander("범위 및 표시 조건"):
        for name, value in state.draft.items():
            st.session_state.setdefault(f"d5_cond_{name}", value)
        with st.form("d5_conditions"):
            first, second = st.columns(2)
            medium = first.selectbox(
                "매체",
                tuple(MEDIA),
                format_func=MEDIA.__getitem__,
                key="d5_cond_medium",
            )
            works = second.multiselect(
                "작품",
                tuple(catalog["work"]),
                format_func=lambda key: (
                    f"{catalog['work'][key].label} · {MEDIA[key.medium]}"
                ),
                key="d5_cond_works",
            )
            all_works = second.checkbox(
                "작품 미선택 시 전체 적용", key="d5_cond_all_works"
            )
            tropes = first.multiselect(
                "전체 일치할 트로프 (AND)",
                tuple(catalog["trope"]),
                format_func=lambda key: catalog["trope"][key].label,
                key="d5_cond_tropes",
            )
            mode = first.selectbox(
                "트로프 조건 적용 방식",
                (HIGHLIGHT, DISPLAY, POPULATION),
                key="d5_cond_mode",
            )
            if st.form_submit_button("범위 적용", type="primary"):
                state.draft.update(
                    medium=medium,
                    works=works,
                    all_works=all_works,
                    tropes=tropes,
                    mode=mode,
                )
                state.conditions = MapConditions(
                    AnalysisFilters(
                        medium=medium,
                        work_keys=None if all_works and not works else tuple(works),
                    ),
                    tuple(tropes),
                    mode,
                )


def _partition(dataset, state):
    conditions = state.conditions
    scope = conditions.filters.scope(dataset)
    matched = dataset.matching_characters(conditions.tropes, scope=scope)
    population = matched if conditions.mode == POPULATION else scope
    display = matched if conditions.mode == DISPLAY else population
    highlighted = matched if conditions.mode == HIGHLIGHT and conditions.tropes else ()
    return (
        state.vectors.scoped_ids(population),
        state.vectors.scoped_ids(display),
        frozenset(state.vectors.scoped_ids(highlighted)),
    )


def render_map(dataset, workspace: Workspace, catalog, analysis=None):
    validate = analysis.validate if analysis else dataset.require_current_permission
    validate()
    state = workspace.character_map
    if state is None:
        state = workspace.character_map = MapState(CharacterVectors(dataset))
    elif state.vectors.dataset is not dataset:
        state.vectors = CharacterVectors(dataset)
    if workspace.map_incoming is not None:
        conditions, mode = workspace.map_incoming
        workspace.map_incoming = None
        state.conditions = MapConditions(conditions.filters, conditions.tropes, mode)
        _set_draft(state.draft, state.conditions)

    st.header(MAP)
    _conditions(state, catalog)
    if st.button("시대별 탐색으로 조건 전달", key="d6_map_transfer"):
        from .eras import ERAS

        workspace.transfer = Conditions(
            state.conditions.filters, state.conditions.tropes
        )
        workspace.transfer_target = ERAS
        workspace.transfer_scope_only = True
    population, visible, highlighted = _partition(dataset, state)
    st.caption(
        f"분석 범위 {len(population):,}명 · 표시 조건 통과 {len(visible):,}명"
        + (
            f" · 강조 일치 {len(highlighted):,}명"
            if state.conditions.tropes and state.conditions.mode == HIGHLIGHT
            else ""
        )
    )
    main, axes = st.tabs(
        ("전체 캐릭터 지도", "캐릭터 특성 비교"),
        key="d5_tab",
        default=state.tab,
        on_change="rerun",
    )
    state.tab = st.session_state["d5_tab"]
    if main.open:
        with main:
            _overall(
                state, workspace, catalog, population, visible, highlighted, validate
            )
    if axes.open:
        with axes:
            _axes(state, workspace, catalog, population, visible, highlighted, validate)
    validate()


def _cached_fit(state, attr, identity, fit, validate, *, run):
    validate()
    cached = getattr(state, attr)
    if run and (cached is None or cached[0] != identity):
        try:
            with st.spinner("좌표를 계산하고 있습니다."):
                result = fit()
        except (ArithmeticError, ValueError, ImportError) as error:
            st.error(
                f"좌표 계산 실패 ({type(error).__name__}). 아래 목록에서 캐릭터를 탐색하세요."
            )
        else:
            validate()
            cached = (identity, result)
            setattr(state, attr, cached)
    validate()
    return cached[1] if cached and cached[0] == identity else None


def _overall(state, workspace, catalog, population, visible, highlighted, validate):
    st.caption(
        "지도는 전체 스냅샷의 트로프 기록을 2차원으로 배치합니다. 좌표축에 특성 의미는 없으며, 지도 거리와 원본 유사도는 별개입니다. 분석 범위 밖은 숨깁니다."
    )
    st.session_state["d5_projection"] = state.projection
    projection = st.radio(
        "좌표 보기",
        ("UMAP", "부분집합 t-SNE"),
        horizontal=True,
        key="d5_projection",
        on_change=_remember_attr,
        args=(state, "projection", "d5_projection"),
    )
    identity = state.vectors.map_identity(workspace.fingerprint)
    if projection == "UMAP":
        run = st.button("전체 지도 계산", key="d5_fit_map", type="primary")
        embedding = _cached_fit(
            state, "map_cache", identity, state.vectors.fit_map, validate, run=run
        )
    else:
        st.caption(
            f"현재 분석 범위에서 최대 {TSNE_LIMIT}명까지 원본 cosine 거리로 계산합니다. 별도의 좌표계입니다."
        )
        run = st.button(
            "부분집합 계산", key="d5_fit_subset", disabled=len(population) > TSNE_LIMIT
        )
        embedding = _cached_fit(
            state,
            "subset_cache",
            state.vectors.subset_identity(workspace.fingerprint, population),
            lambda: state.vectors.fit_subset(population),
            validate,
            run=run,
        )

    def panel():
        key = _select(
            "캐릭터 선택",
            visible,
            state.selections,
            "character",
            format_func=lambda key: _character_label(catalog, key),
        )
        if key is not None:
            _similarity(state, workspace, catalog, key, population)

    with st.container(key="ta_d5_map_grid"):
        chart, details = st.columns((3, 1))
        with chart:
            if embedding is None:
                st.info("좌표 계산을 실행하거나 캐릭터 목록에서 선택하세요.")
            elif embedding.reason:
                st.info(embedding.reason)
            else:
                show = frozenset(visible)
                points = [
                    (key, x, y, _character_label(catalog, key), 1, key in highlighted)
                    for key, x, y in embedding.points
                    if key in show
                ]
                params = (
                    f"SVD {embedding.components}성분 · 이웃 {embedding.neighbors} · Euclidean"
                    if projection == "UMAP"
                    else f"perplexity {embedding.perplexity:.2f} · cosine"
                )
                st.caption(
                    f"{len(points):,}점 · 좌표 계산에서 제외 {embedding.excluded:,}명 · {params} · seed {SEED}"
                )
                if points:
                    _chart(points, state, "character", projection, validate)
                else:
                    st.info("표시 조건에 맞는 좌표가 없습니다.")
        with details:
            panel()


def _character_label(catalog, key):
    entry = catalog["character"][key]
    return f"{entry.label} · {catalog['work'][entry.work].label}"


def _entity(workspace, catalog, key, prefix):
    entry = catalog["character"][key]
    work = catalog["work"][entry.work]
    st.subheader(entry.label)
    st.caption(f"{work.label} · {MEDIA[work.medium]}")
    st.button(
        "캐릭터 상세",
        key=f"d5_{prefix}_detail",
        on_click=open_detail,
        args=(workspace, entry),
    )
    st.button(
        "작품 상세",
        key=f"d5_{prefix}_work",
        on_click=open_detail,
        args=(workspace, work),
    )


def _evidence(catalog, keys):
    if not keys:
        st.caption("기록된 일치 트로프 0개")
        return
    with st.container(height=120, border=False):
        for key in keys:
            st.text(catalog["trope"][key].label)


def _similarity(state, workspace, catalog, key, population):
    _entity(workspace, catalog, key, "map")
    rows = state.vectors.similar(key, population)
    st.caption(
        f"분석 범위 {len(population):,}명 중 자신을 제외한 {len(rows):,}명 · cosine 정렬, 이후 Jaccard와 안정 ID"
    )
    st.caption(
        "Cosine은 공통 수 ÷ 두 기록 수의 기하평균, Jaccard는 공통 수 ÷ 합집합 수입니다. 분모가 0이면 미정입니다."
    )
    lookup = {row.character_id: row for row in rows}

    def label(other):
        row = lookup[other]
        cosine = "미정" if row.cosine is None else f"{row.cosine:.3f}"
        jaccard = "미정" if row.jaccard is None else f"{row.jaccard:.3f}"
        return (
            f"{_character_label(catalog, other)} · cosine {cosine} · Jaccard {jaccard}"
        )

    choice = _select(
        "유사 캐릭터 및 공통 트로프",
        tuple(lookup),
        state.selections,
        "similar",
        format_func=label,
    )
    if choice:
        row = lookup[choice]
        st.caption(f"공통 트로프 {len(row.shared)}개")
        _evidence(catalog, row.shared)
        st.button(
            "유사 캐릭터 상세",
            key="d5_similar_detail",
            on_click=open_detail,
            args=(workspace, catalog["character"][choice]),
        )


def _axis_title(name, labels):
    if name:
        return name
    return " · ".join(labels[:2]) + (
        f" 외 {len(labels) - 2}개" if len(labels) > 2 else ""
    )


def _example(state, options):
    for key, value in zip(("x", "y"), options, strict=True):
        st.session_state[f"d5_axis_{key}"] = list(value)
        st.session_state[f"d5_name_{key}"] = ""
    state.axes = options
    state.names = ("", "")


def _axes(state, workspace, catalog, population, visible, highlighted, validate):
    st.caption(
        "점수는 축에 선택한 고유 트로프 중 기록된 개수의 비율입니다. 0점은 일치 기록 0개를 뜻합니다. 심리적 강도나 성격을 판정할 수 없습니다."
    )
    options = tuple(
        tuple(
            key
            for name in names
            for key, entry in catalog["trope"].items()
            if entry.source == DEMO_V2_SOURCE and entry.original == name
        )
        for names in EXAMPLE
    )
    example_available = all(len(keys) == 3 for keys in options)
    st.button(
        "v2 예시 적용",
        key="d5_example",
        disabled=not example_available,
        on_click=_example,
        args=(state, options),
    )
    if not example_available:
        st.caption("현재 카탈로그에서 v2 예시를 구성할 수 없습니다.")
    with st.form("d5_axes"):
        for index, axis in enumerate(("x", "y")):
            st.session_state.setdefault(f"d5_axis_{axis}", list(state.axes[index]))
            st.session_state.setdefault(f"d5_name_{axis}", state.names[index])
        x, y = st.columns(2)
        inputs = [
            (
                col.multiselect(
                    f"{axis.upper()}축 트로프",
                    tuple(catalog["trope"]),
                    format_func=lambda key: catalog["trope"][key].label,
                    key=f"d5_axis_{axis}",
                ),
                col.text_input(f"{axis.upper()}축 이름", key=f"d5_name_{axis}"),
            )
            for col, axis in ((x, "x"), (y, "y"))
        ]
        if st.form_submit_button("축 적용", type="primary"):
            state.axes = tuple(tuple(dict.fromkeys(keys)) for keys, _ in inputs)
            state.names = tuple(name.strip() for _, name in inputs)
    if not all(state.axes):
        st.info("X축과 Y축을 각각 설정하세요.")
        return
    labels = [tuple(catalog["trope"][key].label for key in keys) for keys in state.axes]
    titles = tuple(
        _axis_title(name, names)
        for name, names in zip(state.names, labels, strict=True)
    )
    with st.expander("적용된 X/Y축 구성"):
        for axis, name, names in zip(("X", "Y"), titles, labels, strict=True):
            st.markdown(f"**{axis}축 · {name} · 분모 {len(names)}개**")
            _evidence(catalog, state.axes[0 if axis == "X" else 1])
    axis_key = (population, *state.axes)
    if state.axis_cache is None or state.axis_cache[0] != axis_key:
        state.axis_cache = (axis_key, state.vectors.compare(population, *state.axes))
    groups = state.axis_cache[1]
    visible = frozenset(visible)
    st.session_state["d5_zero"] = state.show_zero
    show_zero = st.checkbox(
        "양축 0점 표시",
        key="d5_zero",
        on_change=_remember_attr,
        args=(state, "show_zero", "d5_zero"),
    )
    zero_count = sum(
        len(group.members) for group in groups if not group.x and not group.y
    )
    zero_hidden = 0
    choices = {}
    points = []
    for group in groups:
        members = tuple(key for key in group.members if key in visible)
        if not show_zero and not group.x and not group.y:
            zero_hidden += len(members)
            continue
        if not members:
            continue
        nx, ny = len(state.axes[0]), len(state.axes[1])
        key = f"{int(group.x * nx)}/{nx} · {int(group.y * ny)}/{ny}"
        choices[key] = (members, len(group.members))
        points.append(
            (
                key,
                float(group.x),
                float(group.y),
                key,
                len(members),
                bool(highlighted.intersection(members)),
            )
        )
    count = sum(len(members) for members, _ in choices.values())
    st.caption(
        f"분석 범위 {len(population):,}명 · 양축 0점 {zero_count:,}명 · 0점 표시 제외 {zero_hidden:,}명 · 표시 {count:,}명"
    )
    with st.container(key="ta_d5_axes_grid"):
        chart, details = st.columns((3, 1))
        with chart:
            if points:
                _chart(points, state, "group", "axes", validate, axes=titles)
            else:
                st.info("표시 조건에 맞는 좌표가 없습니다.")
        with details:
            group = _select(
                "동점 좌표 선택 (X · Y)",
                tuple(choices),
                state.selections,
                "group",
                format_func=lambda key: f"{key} · {len(choices[key][0])}명",
            )
            if group:
                members, total = choices[group]
                st.caption(f"해당 좌표 {total:,}명 · 표시 {len(members):,}명")
                member = _select(
                    "동점 캐릭터",
                    members,
                    state.selections,
                    "member",
                    format_func=lambda key: _character_label(catalog, key),
                )
                if member:
                    _entity(workspace, catalog, member, "axes")
                    for axis, keys in zip(("X", "Y"), state.axes, strict=True):
                        evidence = tuple(
                            key for key in keys if key in state.vectors.tropes[member]
                        )
                        st.caption(f"{axis}축 근거 · {len(evidence)}/{len(keys)}")
                        _evidence(catalog, evidence)


def _chart_selected(state, selection_key, chart_key):
    points = st.session_state[chart_key]["selection"]["points"]
    if points:
        state.selections[selection_key] = points[0]["customdata"]


def _chart(points, state, selection_key, name, validate, *, axes=None):
    active = state.selections.get(selection_key)
    figure = go.Figure()
    for highlighted in (False, True):
        subset = [
            (key, x, y, label, count)
            for key, x, y, label, count, mark in points
            if mark == highlighted
        ]
        if not subset:
            continue
        figure.add_scatter(
            mode="markers",
            name="AND 일치" if highlighted else "캐릭터",
            x=[x for _, x, _, _, _ in subset],
            y=[y for _, _, y, _, _ in subset],
            customdata=[key for key, *_ in subset],
            text=[
                f"{escape(label)} · {count}명" if axes else escape(label)
                for _, _, _, label, count in subset
            ],
            hovertemplate="%{text}<extra></extra>",
            marker=dict(
                size=[
                    (min(30, 8 + count**0.5) if axes else 9)
                    + (4 if key == active else 0)
                    for key, _, _, _, count in subset
                ],
                color=[
                    "#F0A025"
                    if key == active
                    else ("#C97B27" if highlighted else "#718347")
                    for key, *_ in subset
                ],
            ),
        )
    revision = sha256(
        repr((name, axes, tuple(key for key, *_ in points))).encode()
    ).hexdigest()[:14]
    figure.update_layout(
        height=520,
        margin=dict(l=24, r=24, t=24, b=32),
        uirevision=revision,
        clickmode="event+select",
        dragmode="pan",
        showlegend=any(point[-1] for point in points),
    )
    if axes:
        figure.update_xaxes(title=axes[0], range=[-0.06, 1.06])
        figure.update_yaxes(title=axes[1], range=[-0.06, 1.06])
    else:
        figure.update_xaxes(showticklabels=False)
        figure.update_yaxes(showticklabels=False)
    chart_key = f"d5_plot_{name}_{revision}"
    st.plotly_chart(
        figure,
        key=chart_key,
        on_select=lambda: _chart_selected(state, selection_key, chart_key),
        selection_mode="points",
        config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True},
    )
    if st.button("차트 확대", key=f"d5_enlarge_{name}"):
        from .discovery import _enlarge_network

        _enlarge_network(figure, f"d5_{name}", validate)
