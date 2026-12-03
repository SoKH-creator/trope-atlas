"""Literal search and paged detail lookup over the dataset indexes."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from .model import Character, Dataset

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


def get_character_detail(
    dataset: Dataset, char_id: str, *, offset: int = 0, limit: int = PAGE_SIZE
) -> CharacterDetail | None:
    """Look up a character by ID and page through its original trope names."""
    character = dataset.characters.get(char_id)
    if character is None:
        return None
    tropes = sorted(dataset.character_to_tropes.get(char_id, ()), key=_name_key)
    return CharacterDetail(character, _window(tropes, offset, limit))


def get_group_detail(
    dataset: Dataset,
    kind: GroupKind,
    name: str,
    *,
    offset: int = 0,
    limit: int = PAGE_SIZE,
) -> GroupDetail | None:
    """Look up an original work or trope name and page through its characters."""
    index = (
        dataset.work_to_characters if kind == "work" else dataset.trope_to_characters
    )
    ids = index.get(name)
    if ids is None:
        return None
    characters = sorted(
        (dataset.characters[char_id] for char_id in ids), key=_character_key
    )
    return GroupDetail(name, _window(characters, offset, limit))
