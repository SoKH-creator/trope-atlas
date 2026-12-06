from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from .identity import LEGACY_SOURCE_ID, stable_id
from .permissions import Grant, require_current

type Medium = Literal["animated", "live", "unknown"]


@dataclass(frozen=True, slots=True, order=True)
class WorkKey:
    medium: Medium
    work_id: str


class AmbiguousWorkError(ValueError):
    """A single work cannot be resolved from the original title."""


class AmbiguousLegacyIDError(ValueError):
    """A legacy ID or name identifies several source entities."""


@dataclass(frozen=True, slots=True)
class Character:
    char_id: str
    char_name: str
    work: str
    medium: Medium
    source_id: str = field(default=LEGACY_SOURCE_ID, kw_only=True)
    source_char_id: str | None = field(default=None, kw_only=True)

    @property
    def internal_id(self) -> str:
        return stable_id(
            "character", self.source_id, self.source_char_id or self.char_id
        )

    @property
    def work_key(self) -> WorkKey:
        return WorkKey(
            self.medium, stable_id("work", self.source_id, self.medium, self.work)
        )


@dataclass(frozen=True, slots=True)
class SourceReport:
    source: str
    medium: Medium
    raw_rows: int
    duplicate_rows: int


@dataclass(frozen=True, slots=True)
class LoadReport:
    sources: tuple[SourceReport, ...]
    character_count: int
    work_count: int
    trope_count: int

    @property
    def raw_rows(self) -> int:
        return sum(source.raw_rows for source in self.sources)

    @property
    def duplicate_rows(self) -> int:
        return sum(source.duplicate_rows for source in self.sources)

    @property
    def mapping_count(self) -> int:
        return self.raw_rows - self.duplicate_rows


@dataclass(frozen=True, slots=True)
class Dataset:
    characters: Mapping[str, Character]
    character_to_tropes: Mapping[str, frozenset[str]]
    trope_to_characters: Mapping[str, frozenset[str]]
    work_to_characters: Mapping[str, frozenset[str]]
    medium_to_characters: Mapping[Medium, frozenset[str]]
    report: LoadReport
    _grants: tuple[Grant, ...] = field(
        default=(), kw_only=True, repr=False, compare=False
    )
    canonical: bool = field(default=False, kw_only=True)
    work_key_to_characters: Mapping[WorkKey, frozenset[str]] = field(init=False)
    work_titles: Mapping[WorkKey, str] = field(init=False)
    _internal_ids: Mapping[str, str] = field(init=False, repr=False)
    _legacy_ids: Mapping[str, tuple[str, ...]] = field(init=False, repr=False)
    trope_ids: Mapping[tuple[str, str], str] = field(init=False, repr=False)
    _trope_names: Mapping[str, str] = field(init=False, repr=False)
    _ambiguous_tropes: frozenset[str] = field(init=False, repr=False)
    trope_id_to_characters: Mapping[str, frozenset[str]] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        works = defaultdict(set)
        titles = {}
        internal = {}
        legacy = defaultdict(list)
        trope_ids = {}
        trope_names = {}
        by_trope_id = defaultdict(set)
        name_to_ids = defaultdict(set)
        for char_id, character in self.characters.items():
            key = character.work_key
            works[key].add(char_id)
            titles[key] = character.work
            internal[character.internal_id] = char_id
            legacy[character.source_char_id or character.char_id].append(char_id)
            for trope in self.character_to_tropes.get(char_id, ()):
                raw_key = (character.source_id, trope)
                if raw_key not in trope_ids:
                    trope_ids[raw_key] = stable_id("trope", *raw_key)
                trope_id = trope_ids[raw_key]
                by_trope_id[trope_id].add(char_id)
                trope_names[trope_id] = trope
                name_to_ids[trope].add(trope_id)
        object.__setattr__(
            self,
            "work_key_to_characters",
            MappingProxyType({key: frozenset(ids) for key, ids in works.items()}),
        )
        object.__setattr__(self, "work_titles", MappingProxyType(titles))
        object.__setattr__(self, "_internal_ids", MappingProxyType(internal))
        object.__setattr__(
            self,
            "_legacy_ids",
            MappingProxyType({key: tuple(ids) for key, ids in legacy.items()}),
        )
        object.__setattr__(self, "trope_ids", MappingProxyType(trope_ids))
        object.__setattr__(self, "_trope_names", MappingProxyType(trope_names))
        object.__setattr__(
            self,
            "_ambiguous_tropes",
            frozenset(name for name, ids in name_to_ids.items() if len(ids) > 1),
        )
        object.__setattr__(
            self,
            "trope_id_to_characters",
            MappingProxyType({key: frozenset(ids) for key, ids in by_trope_id.items()}),
        )

    def require_current_permission(self) -> None:
        require_current(self._grants, full=not self.canonical)

    def resolve_work(self, title: str, *, medium: Medium | None = None) -> WorkKey:
        keys = [
            key
            for key, original in self.work_titles.items()
            if original == title and (medium is None or key.medium == medium)
        ]
        if len(keys) > 1:
            raise AmbiguousWorkError(f"AMBIGUOUS_WORK_KEY: {title!r}")
        if not keys:
            raise KeyError(title)
        return keys[0]

    def resolve_character_id(self, char_id: str) -> str:
        if char_id in self._internal_ids:
            return self._internal_ids[char_id]
        matches = self._legacy_ids.get(char_id, ())
        if len(matches) > 1:
            raise AmbiguousLegacyIDError(f"AMBIGUOUS_LEGACY_ID: {char_id!r}")
        if not matches:
            raise KeyError(char_id)
        return matches[0]

    def iter_mappings(self) -> Iterator[tuple[str, str]]:
        """Yield unique (character ID, trope) pairs in unspecified order."""
        for char_id, tropes in self.character_to_tropes.items():
            for trope in tropes:
                yield char_id, trope

    def trope_label(self, key: str) -> str:
        return self._trope_names.get(key, key)

    def stable_trope_id(self, key: str) -> str:
        if key in self.trope_id_to_characters:
            return key
        name = self.resolve_trope_key(key)
        character = self.characters[next(iter(self.trope_to_characters[name]))]
        return self.trope_ids[character.source_id, name]

    def trope_display_label(self, key: str) -> str:
        label = self.trope_label(key)
        if label not in self._ambiguous_tropes:
            return label
        character = self.characters[next(iter(self.trope_id_to_characters[key]))]
        return f"{label} [{character.source_id}]"

    def analysis_trope_keys(self, char_id: str) -> frozenset[str]:
        tropes = self.character_to_tropes.get(char_id, frozenset())
        if not self._ambiguous_tropes:
            return tropes
        source = self.characters[char_id].source_id
        return frozenset(
            self.trope_ids[source, name] if name in self._ambiguous_tropes else name
            for name in tropes
        )

    def resolve_trope_key(self, key: str) -> str:
        label = self._trope_names.get(key)
        if label is not None:
            return key if label in self._ambiguous_tropes else label
        if key in self._ambiguous_tropes:
            raise AmbiguousLegacyIDError(f"AMBIGUOUS_LEGACY_ID: trope {key!r}")
        if key not in self.trope_to_characters:
            raise KeyError(key)
        return key

    def trope_postings(self, key: str) -> frozenset[str]:
        key = self.resolve_trope_key(key)
        if key in self.trope_id_to_characters:
            return self.trope_id_to_characters[key]
        return self.trope_to_characters[key]

    def scope(
        self,
        *,
        media: Iterable[Medium] | None = None,
        works: Iterable[str] | None = None,
        work_keys: Iterable[WorkKey] | None = None,
    ) -> frozenset[str]:
        """Union each selected dimension, then intersect the dimensions."""
        selections = []
        if media is not None:
            selections.append(_selected(self.medium_to_characters, media))
        if works is not None:
            selections.append(_selected(self.work_to_characters, works))
        if work_keys is not None:
            selections.append(_selected(self.work_key_to_characters, work_keys))
        return (
            selections[0].intersection(*selections[1:])
            if selections
            else frozenset(self.characters)
        )

    def matching_characters(
        self, tropes: Iterable[str], *, scope: frozenset[str] | None = None
    ) -> frozenset[str]:
        """Intersect all requested trope postings within the given scope."""
        postings = []
        for trope in tropes:
            try:
                postings.append(self.trope_postings(trope))
            except KeyError:
                postings.append(frozenset())
        if not postings:
            return (
                frozenset(self.characters)
                if scope is None
                else frozenset(scope.intersection(self.characters))
            )
        if scope is not None:
            postings.append(scope)
        postings.sort(key=len)
        return frozenset(postings[0].intersection(*postings[1:]))


def _selected[K](
    index: Mapping[K, frozenset[str]], keys: Iterable[K]
) -> frozenset[str]:
    return frozenset().union(*(index.get(key, ()) for key in keys))
