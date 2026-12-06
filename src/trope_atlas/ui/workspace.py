"""Dataset-bound workspace state and explicit condition transfer."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from trope_atlas.analysis import AnalysisFilters
from trope_atlas.data import WorkKey

if TYPE_CHECKING:
    from trope_atlas.data.metadata import NameMatch

    from .catalog import Entry, Kind
    from .character_map import MapState
    from .eras import EraState


@dataclass(frozen=True, slots=True)
class Conditions:
    filters: AnalysisFilters = field(default_factory=AnalysisFilters)
    tropes: tuple[str, ...] = ()

    def transfer(self, *, medium: bool, works: bool, tropes: bool) -> "Conditions":
        return Conditions(
            replace(
                self.filters,
                medium=self.filters.medium if medium else None,
                works=self.filters.works if works else (),
                work_keys=self.filters.work_keys if works else None,
            ),
            self.tropes if tropes else (),
        )


@dataclass(slots=True)
class Workspace:
    fingerprint: str
    applied: dict[str, Conditions] = field(default_factory=dict)
    edits: dict[str, Conditions] = field(default_factory=dict)
    pair_edits: dict[str, tuple[str | None, ...]] = field(default_factory=dict)
    analysis_widgets: dict[str, object] = field(default_factory=dict)
    query: str = ""
    search_context: tuple[str, str | None, str] | None = None
    search_matches: dict[Kind, tuple[list[Entry], dict[object, NameMatch]]] = field(
        default_factory=dict, repr=False
    )
    search_suggestions: dict[tuple[Kind, ...], list[Entry]] = field(
        default_factory=dict, repr=False
    )
    medium: str | None = None
    sort: str = "이름"
    tabs: dict[str, int] = field(default_factory=dict)
    sorts: dict[str, tuple[str, bool]] = field(default_factory=dict)
    history: list[tuple[str, object]] = field(default_factory=list)
    selected: tuple[str, ...] = ()
    incoming: dict[str, Conditions] = field(default_factory=dict)
    transfer_has_edits: bool = False
    transfer: Conditions | None = None
    transfer_target: str | None = None
    character_map: MapState | None = None
    map_incoming: tuple[Conditions, str] | None = None
    detail_similarity: MapState | None = None
    detail_queries: dict[str, str] = field(default_factory=dict)
    detail_tabs: dict[str, str] = field(default_factory=dict)
    detail_related_focus: dict[WorkKey, str] = field(default_factory=dict)
    detail_transfer_focus: str | tuple[WorkKey, int] | None = None
    detail_map_focus: str | None = None
    detail_era_focus: tuple[WorkKey, int, bool] | None = None
    eras: EraState | None = None
    transfer_scope_only: bool = False
    transfer_tropes_only: bool = False
    transfer_work_only: bool = False
    transfer_context: str = ""
    transfer_exclusion: str = ""
    link_history: list[tuple[str, str, str]] = field(default_factory=list)
    discovery_mode: str = "수동 조합 탐색"
    candidate_focus: tuple[str, ...] | None = None

    def clear_transfer(self) -> None:
        self.transfer = None
        self.transfer_target = None
        self.transfer_has_edits = False
        self.transfer_scope_only = False
        self.transfer_tropes_only = False
        self.transfer_work_only = False
        self.transfer_context = ""
        self.transfer_exclusion = ""
        self.detail_transfer_focus = None
