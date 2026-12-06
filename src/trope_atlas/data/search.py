"""Literal search and paged detail lookup over the dataset indexes."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from .model import Character, Dataset
from .text import search_key

PAGE_SIZE = 100
type GroupKind = Literal["work", "trope"]


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: tuple[T, ...]
    total: int


@dataclass(frozen=True, slots=True)
class GroupHit:
    name: str
    character_count: int


@dataclass(frozen=True, slots=True)
class CharacterDetail:
    character: Character
    tropes: Page[str]


@dataclass(frozen=True, slots=True)
class GroupDetail:
    name: str
    characters: Page[Character]


def _name_key(name: str) -> tuple[str, str]:
    return name.casefold(), name


def _character_key(
    character: Character,
) -> tuple[tuple[str, str], tuple[str, str], str]:
    return _name_key(character.char_name), _name_key(character.work), character.char_id


def _window[T](items: list[T], offset: int, limit: int) -> Page[T]:
    if offset < 0 or limit < 1:
        raise ValueError("offset must be nonnegative and limit must be positive")
    return Page(tuple(items[offset : offset + limit]), len(items))


def _search[T](
    entries: Iterable[tuple[str, T]],
    query: str,
    offset: int,
    limit: int,
    tie_key: Callable[[T], tuple] = lambda _: (),
) -> Page[T]:
    needle = query.strip().casefold()
    matches = []
    if needle:
        for name, item in entries:
            normalized = name.casefold()
            if needle in normalized:
                rank = (
                    0
                    if normalized == needle
                    else 1
                    if normalized.startswith(needle)
                    else 2
                )
                matches.append((rank, normalized, name, item))
    matches.sort(key=lambda match: (*match[:3], tie_key(match[3])))
    return _window([match[3] for match in matches], offset, limit)


def search_characters(
    dataset: Dataset, query: str, *, offset: int = 0, limit: int = PAGE_SIZE
) -> Page[Character]:
    """Search character names, keeping separate rows for distinct IDs."""
    return _search(
        ((character.char_name, character) for character in dataset.characters.values()),
        query,
        offset,
        limit,
        _character_key,
    )


def search_groups(
    dataset: Dataset,
    kind: GroupKind,
    query: str,
    *,
    offset: int = 0,
    limit: int = PAGE_SIZE,
) -> Page[GroupHit]:
    """Search original work or trope names and report unique character counts."""
    index = (
        dataset.work_to_characters if kind == "work" else dataset.trope_to_characters
    )
    return _search(
        ((name, GroupHit(name, len(ids))) for name, ids in index.items()),
        query,
        offset,
        limit,
    )


def search_tropes(
    dataset: Dataset, query: str, *, offset: int = 0, limit: int = PAGE_SIZE
) -> Page[tuple[str, GroupHit]]:
    """Find original trope names with an independent match for each source ID."""
    needle = search_key(query)
    matches = [
        (trope_id, GroupHit(dataset.trope_display_label(trope_id), len(ids)))
        for trope_id, ids in sorted(dataset.trope_id_to_characters.items())
        if needle and needle in search_key(dataset.trope_label(trope_id))
    ]
    return _window(matches, offset, limit)


def get_character_detail(
    dataset: Dataset, char_id: str, *, offset: int = 0, limit: int = PAGE_SIZE
) -> CharacterDetail | None:
    """Look up a character by ID and page through its original trope names."""
    try:
        char_id = dataset.resolve_character_id(char_id)
    except KeyError:
        return None
    character = dataset.characters[char_id]
    tropes = sorted(dataset.character_to_tropes.get(char_id, ()), key=_name_key)
    return CharacterDetail(character, _window(tropes, offset, limit))


def get_evidence_characters(
    dataset: Dataset,
    tropes: Iterable[str],
    *,
    scope: frozenset[str] | None = None,
    offset: int = 0,
    limit: int = PAGE_SIZE,
) -> Page[Character]:
    """Page through characters with every selected exact trope name.

    Duplicate names and selection order have no effect. An empty selection,
    unknown trope or scope ID, negative offset, or nonpositive limit raises
    ValueError. None uses the full dataset; an empty scope matches nobody.
    The total counts unique IDs before pagination, including beyond the last page.
    """
    names = tuple(dict.fromkeys(tropes))
    if not names:
        raise ValueError("Choose at least one trope.")
    try:
        names = tuple(dataset.resolve_trope_key(name) for name in names)
    except KeyError as error:
        raise ValueError(f"Unknown trope: {error.args[0]!r}") from error
    if scope is not None:
        for char_id in scope:
            if char_id not in dataset.characters:
                raise ValueError(f"Unknown character ID in scope: {char_id!r}")

    ids = dataset.matching_characters(names, scope=scope)
    return _page_characters(dataset, ids, offset, limit)


def _page_characters(
    dataset: Dataset, ids: Iterable[str], offset: int, limit: int
) -> Page[Character]:
    characters = sorted(
        (dataset.characters[char_id] for char_id in ids), key=_character_key
    )
    return _window(characters, offset, limit)


def get_group_detail(
    dataset: Dataset,
    kind: GroupKind,
    name: str,
    *,
    offset: int = 0,
    limit: int = PAGE_SIZE,
) -> GroupDetail | None:
    """Look up an original work or trope name and page through its characters."""
    try:
        ids = (
            dataset.work_to_characters.get(name)
            if kind == "work"
            else dataset.trope_postings(name)
        )
    except KeyError:
        return None
    if ids is None:
        return None
    return GroupDetail(name, _page_characters(dataset, ids, offset, limit))
