"""Dataset-bound workspace state and explicit condition transfer."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from trope_atlas.analysis import AnalysisFilters

if TYPE_CHECKING:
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
    eras: EraState | None = None
    transfer_scope_only: bool = False
