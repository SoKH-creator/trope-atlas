from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal, Protocol

from .metadata import EntityKind, MetadataRepository
from .metadata_policy import LOCAL_METADATA, authorize_metadata
from .text import search_key

type AdapterKind = Literal[
    "aloha_mapping",
    "gala_definition",
    "gala_film_tv",
    "tvtropes2imdb",
    "imdb_basics",
    "imdb_akas",
    "anime_offline_db",
]

_ENTITY: dict[AdapterKind, EntityKind] = {
    "aloha_mapping": "trope",
    "gala_definition": "trope",
    "gala_film_tv": "work",
    "tvtropes2imdb": "work",
    "imdb_basics": "work",
    "imdb_akas": "work",
    "anime_offline_db": "work",
}


@dataclass(frozen=True, slots=True)
class LinkTarget:
    entity_id: str
    original: str
    medium: str | None = None
    edition: str | None = None


@dataclass(frozen=True, slots=True)
class LinkObservation:
    title: str
    locator: str
    edition: str | None = None
    medium: str | None = None
    namespace: str | None = None
    external_id: str | None = None
    confidence_tier: str | None = None


class SourceAdapter(Protocol):
    """Supply typed observations after the source-specific access check."""

    kind: AdapterKind
    source_id: str

    def observations(self) -> Iterable[LinkObservation]: ...


@dataclass(frozen=True, slots=True)
class LinkCandidate:
    entity_id: str
    source_id: str
    observation: LinkObservation
    method: Literal["exact", "normalized"]
    conflict: bool


def candidates(
    adapter: SourceAdapter, targets: Iterable[LinkTarget]
) -> tuple[LinkCandidate, ...]:
    """Connect typed observations without assuming any upstream file layout."""
    authorize_metadata(adapter.source_id, adapter.kind, *LOCAL_METADATA)
    targets = tuple(targets)
    found = []
    for observed in adapter.observations():
        key = search_key(observed.title)
        if not key or not observed.locator.strip():
            raise ValueError("A link observation requires a title and source locator.")
        exact = [target for target in targets if target.original == observed.title]
        matches = exact or [
            target for target in targets if search_key(target.original) == key
        ]
        found.extend(
            LinkCandidate(
                target.entity_id,
                adapter.source_id,
                observed,
                "exact" if exact else "normalized",
                len(matches) != 1
                or bool(
                    observed.medium
                    and target.medium
                    and observed.medium != target.medium
                )
                or bool(
                    observed.edition
                    and target.edition
                    and observed.edition != target.edition
                ),
            )
            for target in sorted(matches, key=lambda item: item.entity_id)
        )
    claims = defaultdict(set)
    for item in found:
        observed = item.observation
        if observed.external_id is not None:
            claims[item.entity_id, observed.namespace].add(
                (observed.external_id, observed.edition)
            )
    return tuple(
        replace(item, conflict=True)
        if len(claims[item.entity_id, item.observation.namespace]) > 1
        else item
        for item in found
    )


def stage_identifier(
    repository: MetadataRepository, adapter: SourceAdapter, candidate: LinkCandidate
) -> str:
    """Persist a proposed work link. Trope and definition links stay references."""
    observation = candidate.observation
    if (
        _ENTITY[adapter.kind] != "work"
        or candidate.source_id != adapter.source_id
        or observation.namespace is None
        or observation.external_id is None
    ):
        raise ValueError("A work identifier candidate is required.")
    authorize_metadata(adapter.source_id, adapter.kind, *LOCAL_METADATA)
    return repository.propose_identifier(
        candidate.entity_id,
        observation.namespace,
        observation.external_id,
        candidate.source_id,
        candidate_method=f"{adapter.kind}:{candidate.method}",
        edition_scope=observation.edition,
        conflict=candidate.conflict,
        confidence_tier=observation.confidence_tier,
        observation_locator=observation.locator,
    )
