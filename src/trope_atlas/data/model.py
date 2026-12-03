from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

type Medium = Literal["animated", "live", "unknown"]


@dataclass(frozen=True, slots=True)
class Character:
    char_id: str
    char_name: str
    work: str
    medium: Medium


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

    def iter_mappings(self) -> Iterator[tuple[str, str]]:
        """Yield unique (character ID, trope) pairs in unspecified order."""
        for char_id, tropes in self.character_to_tropes.items():
            for trope in tropes:
                yield char_id, trope

    def scope(
        self,
        *,
        media: Iterable[Medium] | None = None,
        works: Iterable[str] | None = None,
    ) -> frozenset[str]:
        """Union each selected dimension, then intersect the dimensions."""
        if media is None:
            if works is None:
                return frozenset(self.characters)
            return _selected(self.work_to_characters, works)
        if works is None:
            return _selected(self.medium_to_characters, media)
        return _selected(self.medium_to_characters, media) & _selected(
            self.work_to_characters, works
        )

    def matching_characters(
        self, tropes: Iterable[str], *, scope: frozenset[str] | None = None
    ) -> frozenset[str]:
        """Intersect all requested trope postings within the given scope."""
        postings = [
            self.trope_to_characters.get(trope, frozenset()) for trope in tropes
        ]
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
