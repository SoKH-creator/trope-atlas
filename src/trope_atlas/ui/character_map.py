"""D5 distribution views for the currently authorized dataset."""

from dataclasses import dataclass, field
from hashlib import sha256
from html import escape
from operator import attrgetter, itemgetter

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
from trope_atlas.data.text import search_key
from trope_atlas.ui.resources import (
    MAP_GUIDANCE,
    SHARED_TROPES_GUIDANCE,
    SIMILARITY_GUIDANCE,
)

from . import submission_scope
from .browse import open_detail
from .explorer import validate_panel
from .resources import MEDIA
from .result_table import render_selectable_results, retain_selection
from .theme import GRAPH_SECONDARY, PRIMARY, SELECTION_OUTLINE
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
    similarity_cache: tuple[tuple, tuple] | None = None
    selections: dict = field(default_factory=dict)
    show_zero: bool = False
    projection: str = "UMAP"
    tab: str = "전체 캐릭터 지도"


def _remember_attr(state, attr, widget):
    setattr(state, attr, st.session_state[widget])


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
                placeholder="작품을 선택하세요",
            )
            all_works = second.checkbox(
                "작품 미선택 시 전체 적용", key="d5_cond_all_works"
            )
            tropes = first.multiselect(
                "전체 일치할 트로프 (AND)",
                tuple(catalog["trope"]),
                format_func=lambda key: catalog["trope"][key].label,
                key="d5_cond_tropes",
                placeholder="트로프를 선택하세요",
            )
            mode = first.selectbox(
                "트로프 조건 적용 방식",
                (HIGHLIGHT, DISPLAY, POPULATION),
                key="d5_cond_mode",
            )

            def reset_draft():
                _set_draft(state.draft, MapConditions())
                for name, value in state.draft.items():
                    st.session_state[f"d5_cond_{name}"] = value

            reset, apply = st.columns(2)
            reset.form_submit_button("초기화", on_click=reset_draft)
            if apply.form_submit_button("범위 적용", type="primary"):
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

    focus = workspace.detail_map_focus
    if focus is not None:
        workspace.detail_map_focus = None
        state.tab = "전체 캐릭터 지도"
        st.session_state.pop("d5_tab", None)
        state.selections["character"] = focus

    st.header(MAP)
    st.caption(MAP_GUIDANCE)
    _conditions(state, catalog)
    from .eras import ERAS
    from .portal import DISCOVERY

    for target, label, key in (
        (DISCOVERY, "수동 조합 탐색으로 조건 전달", "d5_discovery_transfer"),
        (ERAS, "시대별 탐색으로 조건 전달", "d6_map_transfer"),
    ):
        if target == ERAS and not submission_scope.SHOW_ERAS:
            continue
        if st.button(label, key=key):
            workspace.transfer = Conditions(
                state.conditions.filters, state.conditions.tropes
            )
            workspace.transfer_target = target
            workspace.transfer_scope_only = True
            workspace.transfer_context = (
                f"지도 AND 사용 방식 · {state.conditions.mode}. "
                "매체와 작품을 기본 전달합니다. 조합을 선택하면 대상의 일치 조건으로 적용합니다."
            )
    population, visible, highlighted = _partition(dataset, state)
    if focus is not None and focus not in visible:
        st.info("현재 표시 범위에 선택한 캐릭터가 없습니다.")
    st.caption(
        f"분석 범위 {len(population):,}명 · 표시 조건 통과 {len(visible):,}명"
        + (
            f" · 강조 일치 {len(highlighted):,}명"
            if state.conditions.tropes and state.conditions.mode == HIGHLIGHT
            else ""
        )
    )
    if not submission_scope.SHOW_TRAIT_COMPARISON:
        st.subheader("전체 캐릭터 지도")
        _overall(state, workspace, catalog, population, visible, highlighted, validate)
        validate()
        return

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
        "지도는 전체 스냅샷의 트로프 기록을 2차원으로 배치합니다. 좌표축에 특성 의미는 없으며, 분석 범위 밖은 숨깁니다."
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
        st.caption("첫 UMAP 계산은 JIT 준비로 시간이 걸릴 수 있습니다.")
        run = st.button("전체 지도 계산", key="d5_fit_map", type="primary")
        embedding = _cached_fit(
            state, "map_cache", identity, state.vectors.fit_map, validate, run=run
        )
    else:
        st.caption(
            f"현재 분석 범위 {len(population):,}명 · 최대 {TSNE_LIMIT}명 · 원본 cosine 거리 · 별도 좌표계"
        )
        if len(population) > TSNE_LIMIT:
            st.info(
                "분석 범위를 250명 이하로 줄이세요. 상단 범위 및 표시 조건에서 작품 등을 선택한 뒤 "
                "조건을 적용하세요. 표시만 제한하는 것은 분석 범위를 줄이지 않습니다."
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

    _overall_results(
        state,
        workspace,
        catalog,
        population,
        visible,
        highlighted,
        validate,
        embedding,
        projection,
    )


@st.fragment
def _overall_results(
    state,
    workspace,
    catalog,
    population,
    visible,
    highlighted,
    validate,
    embedding,
    projection,
):
    validate_panel(validate)
    key = retain_selection(state.selections, "character", visible)
    with st.container(key="ta_analysis_two_map"):
        chart, details = st.columns((3, 1))
        with chart:
            if embedding is None:
                st.info("좌표 계산을 실행하거나 캐릭터 검색에서 선택하세요.")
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
                    _chart(
                        points,
                        state,
                        "character",
                        projection,
                        validate,
                        coordinates=embedding.points,
                        selected_label=catalog["character"][key].label if key else None,
                    )
                else:
                    st.info("표시 조건에 맞는 좌표가 없습니다.")
        with details, st.container(border=True, key="ta_inspector_map"):
            _character_search(state, catalog, visible)
            if key is None:
                st.caption("검색 결과나 지도에서 캐릭터를 선택하세요.")
            else:
                _entity(workspace, catalog, key, "map")
    if key is not None:
        _similarity(state, workspace, catalog, key, population, validate)
    validate_panel(validate)


def _character_search(state, catalog, visible):
    query = search_key(st.text_input("캐릭터 검색", key="d5_character_query"))
    if not query:
        return
    characters = catalog["character"]
    matches = [(characters[key].rank(query), key) for key in visible]
    matches = sorted((rank, key) for rank, key in matches if rank < 3)[:8]
    if not matches:
        st.caption("표시 범위에서 일치하는 캐릭터가 없습니다.")
    for _, key in matches:
        entry = characters[key]
        st.button(
            f"{_character_label(catalog, key)} · {MEDIA[entry.work.medium]}",
            key=f"d5_search_result_{key}",
            width="stretch",
            type="primary" if state.selections.get("character") == key else "secondary",
            on_click=state.selections.__setitem__,
            args=("character", key),
        )


def _character_label(catalog, key):
    entry = catalog["character"][key]
    return f"{entry.label} · {catalog['work'][entry.work].label}"


def _entity(workspace, catalog, key, prefix):
    entry = catalog["character"][key]
    work = catalog["work"][entry.work]
    st.markdown(f"**{escape(entry.korean or entry.original)}**")
    if entry.korean:
        st.caption(entry.original)
    st.caption(f"{work.label} · {MEDIA[work.medium]}")
    if st.button("캐릭터 상세", key=f"d5_{prefix}_detail"):
        open_detail(workspace, entry)
        st.rerun()
    if st.button("작품 상세", key=f"d5_{prefix}_work"):
        open_detail(workspace, work)
        st.rerun()


def _evidence(catalog, keys, *, max_height=280):
    if not keys:
        st.caption("기록된 일치 트로프 0개")
        return
    with st.container(
        height=max_height if len(keys) > max_height // 36 else "content",
        border=False,
    ):
        for key in keys:
            st.text(catalog["trope"][key].label)


def _character_search_text(catalog, key):
    entry = catalog["character"][key]
    work = catalog["work"][entry.work]
    return " ".join((entry.label, *entry.aliases, work.label, *work.aliases))


def _score(value):
    return "미정" if value is None else f"{value:.3f}"


@st.fragment
def _similarity(
    state, workspace, catalog, key, population, validate, *, name="d5_similarity"
):
    validate_panel(validate)
    st.subheader("유사 캐릭터 탐색")
    st.caption(f"기준 캐릭터 · {_character_label(catalog, key)}")
    cache_key = (workspace.fingerprint, population, key)
    if state.similarity_cache is None or state.similarity_cache[0] != cache_key:
        state.similarity_cache = (cache_key, state.vectors.similar(key, population))
        state.selections.pop(name, None)
        workspace.tabs[name] = 1
    rows = state.similarity_cache[1]
    st.caption(
        f"분석 범위 {len(population):,}명 · 자신을 제외한 {len(rows):,}명 · "
        "기본 순서 Cosine, Jaccard, 안정 ID"
    )
    st.caption(
        "Cosine은 공통 수 ÷ 두 기록 수의 기하평균, Jaccard는 공통 수 ÷ 합집합 수입니다. "
        "분모가 0이면 미정입니다. 두 지표는 원본 트로프 기록에서 계산합니다."
    )
    columns = (
        (
            "이름 / 작품",
            lambda row: _character_label(catalog, row.character_id).casefold(),
            False,
        ),
        ("Cosine", attrgetter("cosine"), True),
        ("Jaccard", attrgetter("jaccard"), True),
        ("공통 수", lambda row: len(row.shared), True),
    )
    layout = (
        "ta_analysis_two_similarity"
        if name == "d5_similarity"
        else "ta_detail_two_similarity"
    )
    with st.container(key=layout):
        listing, details = st.columns((2, 1))
        with listing:
            st.caption(SIMILARITY_GUIDANCE)
            choice = render_selectable_results(
                rows,
                columns,
                attrgetter("character_id"),
                lambda row: (
                    _character_label(catalog, row.character_id),
                    _score(row.cosine),
                    _score(row.jaccard),
                    len(row.shared),
                ),
                name=name,
                size=10,
                sorts=workspace.sorts,
                pages=workspace.tabs,
                selections=state.selections,
                widths=(46, 18, 18, 18),
                search_text=lambda row: _character_search_text(
                    catalog, row.character_id
                ),
            )
        with details, st.container(border=True, key="ta_inspector_similarity"):
            st.subheader("비교 대상")
            if choice is None:
                st.caption("목록에서 비교할 캐릭터를 선택하세요.")
            else:
                row = next(row for row in rows if row.character_id == choice)
                _entity(workspace, catalog, choice, "similar")
                st.caption(f"공통 트로프 {len(row.shared)}개")
                st.caption(SHARED_TROPES_GUIDANCE)
                _evidence(catalog, row.shared)
    validate_panel(validate)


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
        with st.container(key="ta_d5_axis_inputs"):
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
    _axis_results(
        state, workspace, catalog, population, visible, highlighted, validate, titles
    )


@st.fragment
def _axis_results(
    state, workspace, catalog, population, visible, highlighted, validate, titles
):
    validate_panel(validate)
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
        nx, ny = map(len, state.axes)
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
    active = retain_selection(state.selections, "group", choices)
    with st.container(key="ta_analysis_two_axes"):
        chart, details = st.columns((3, 1))
        with chart:
            if points:
                _chart(
                    points,
                    state,
                    "group",
                    "axes",
                    validate,
                    axes=titles,
                    coordinates=state.axes,
                )
            else:
                st.info("표시 조건에 맞는 좌표가 없습니다.")
        with details, st.container(border=True, key="ta_inspector_axes"):
            st.subheader("선택 좌표")
            if active is None:
                st.caption("차트나 좌표 목록에서 점을 선택하세요.")
            else:
                members, total = choices[active]
                st.caption(f"해당 좌표 {total:,}명 · 표시 {len(members):,}명")
                for axis, score in zip(("X", "Y"), active.split(" · "), strict=True):
                    numerator, denominator = map(int, score.split("/"))
                    st.progress(numerator / denominator, text=f"{axis}축 · {score}")
                st.caption(
                    "각 막대는 일치 트로프 비율입니다. 동점 캐릭터의 구성은 다를 수 있습니다."
                )
            with st.expander("좌표 목록 보기"):
                columns = (
                    ("X축", lambda row: row[1], True),
                    ("Y축", lambda row: row[2], True),
                    ("표시 인원", lambda row: row[4], True),
                )
                render_selectable_results(
                    points,
                    columns,
                    itemgetter(0),
                    lambda row: (*row[0].split(" · "), f"{row[4]:,}명"),
                    name="group",
                    size=10,
                    sorts=workspace.sorts,
                    pages=workspace.tabs,
                    selections=state.selections,
                )
    members = choices[active][0] if active is not None else ()
    _axis_members(state, workspace, catalog, members, active, validate)
    validate_panel(validate)


@st.fragment
def _axis_members(state, workspace, catalog, members, group, validate):
    validate_panel(validate)
    previous = state.selections.get("d5_member")
    member = retain_selection(state.selections, "d5_member", members)
    if previous is not None and member is None:
        st.caption("이전에 선택한 캐릭터가 현재 좌표에 없어 선택을 해제했습니다.")
    if group is None:
        return
    st.subheader(f"해당 캐릭터 · 표시 {len(members):,}명")
    x_score, y_score = group.split(" · ")
    columns = (
        ("이름 / 작품", lambda key: _character_label(catalog, key).casefold(), False),
        ("X축", lambda _: x_score, True),
        ("Y축", lambda _: y_score, True),
    )
    with st.container(key="ta_analysis_two_axis_members"):
        listing, details = st.columns((3, 1))
        with listing:
            member = render_selectable_results(
                members,
                columns,
                str,
                lambda key: (_character_label(catalog, key), x_score, y_score),
                name="d5_member",
                size=10,
                sorts=workspace.sorts,
                pages=workspace.tabs,
                selections=state.selections,
                widths=(60, 20, 20),
                search_text=lambda key: _character_search_text(catalog, key),
            )
        with details, st.container(border=True, key="ta_inspector_axis_member"):
            if member is None:
                st.caption("목록에서 캐릭터를 선택하세요.")
            else:
                _entity(workspace, catalog, member, "axes")
                for axis, keys in zip(("X", "Y"), state.axes, strict=True):
                    evidence = tuple(
                        key for key in keys if key in state.vectors.tropes[member]
                    )
                    st.caption(f"{axis}축 일치 트로프 · {len(evidence)}/{len(keys)}")
                    _evidence(catalog, evidence)
    validate_panel(validate)


def _chart_selected(state, selection_key, chart_key, allowed):
    points = st.session_state[chart_key]["selection"]["points"]
    if points and (key := points[0].get("customdata")) in allowed:
        state.selections[selection_key] = key


def _chart(
    points,
    state,
    selection_key,
    name,
    validate,
    *,
    coordinates,
    axes=None,
    selected_label=None,
):
    active = state.selections.get(selection_key)
    theme = st.context.theme.type or "light"
    figure = go.Figure()
    selected = next((point for point in points if point[0] == active), None)
    for highlighted in (False, True):
        subset = [
            (key, x, y, label, count)
            for key, x, y, label, count, mark in points
            if mark == highlighted and (axes or key != active)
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
                    min(28, max(8, 3 * count**0.5)) if axes else 9
                    for _, _, _, _, count in subset
                ],
                color=PRIMARY[theme] if highlighted else GRAPH_SECONDARY[theme],
                line=dict(
                    width=[3 if key == active else 0 for key, *_ in subset],
                    color=SELECTION_OUTLINE[theme],
                ),
            ),
        )
    if selected is not None and not axes:
        key, x, y, label, _, highlighted = selected
        figure.add_scatter(
            x=[x],
            y=[y],
            mode="markers",
            customdata=[key],
            hoverinfo="skip",
            showlegend=False,
            marker=dict(
                size=22,
                color="rgba(0,0,0,0)",
                line=dict(width=2, color=SELECTION_OUTLINE[theme]),
            ),
        )
        figure.add_scatter(
            x=[x],
            y=[y],
            mode="markers+text",
            name="AND 일치" if highlighted else "선택 캐릭터",
            customdata=[key],
            text=[escape(selected_label)],
            textposition="top center",
            cliponaxis=False,
            hovertext=[escape(label)],
            hovertemplate="%{hovertext}<extra></extra>",
            showlegend=highlighted
            and not any(mark for other, _, _, _, _, mark in points if other != key),
            marker=dict(size=16, color=PRIMARY[theme]),
        )
    revision = sha256(repr((name, coordinates)).encode()).hexdigest()[:14]
    figure.update_layout(
        height=520,
        margin=dict(l=24, r=24, t=24, b=32),
        uirevision=revision,
        clickmode="event+select",
        dragmode="pan",
        showlegend=any(point[-1] for point in points),
    )
    if axes:
        figure.update_xaxes(
            title=escape(axes[0]).replace(" · ", "<br>"), range=[-0.06, 1.06]
        )
        figure.update_yaxes(
            title=escape(axes[1]).replace(" · ", "<br>"), range=[-0.06, 1.06]
        )
    else:
        figure.update_xaxes(showticklabels=False)
        figure.update_yaxes(showticklabels=False)
    chart_key = f"d5_plot_{name}_{revision}"
    allowed = frozenset(key for key, *_ in points)
    st.plotly_chart(
        figure,
        key=chart_key,
        on_select=lambda: _chart_selected(state, selection_key, chart_key, allowed),
        selection_mode="points",
        config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True},
    )
    if st.button("차트 확대", key=f"d5_enlarge_{name}"):
        from .discovery import _enlarge_network

        _enlarge_network(figure, f"d5_{name}", validate)
