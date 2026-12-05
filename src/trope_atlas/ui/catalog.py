"""Presentation records keyed by the existing dataset identities."""

from collections import Counter
from dataclasses import dataclass
from typing import Literal

from trope_atlas.data.demo import DEMO_SOURCE, fictional_metadata
from trope_atlas.data.model import Dataset, Medium, WorkKey
from trope_atlas.data.text import search_key

type Kind = Literal["character", "work", "trope"]


@dataclass(frozen=True, slots=True)
class Entry:
    kind: Kind
    key: str | WorkKey
    original: str
    source: str
    korean: str = ""
    aliases: tuple[str, ...] = ()
    year: int | None = None
    work: WorkKey | None = None
    medium: Medium | None = None
    media: frozenset[Medium] = frozenset()
    characters: int = 0
    works: int = 0
    tropes: int = 0

    @property
    def label(self) -> str:
        return f"{self.korean} ({self.original})" if self.korean else self.original

    def rank(self, needle: str) -> int:
        names = [
            search_key(name) for name in (self.original, self.korean, *self.aliases)
        ]
        if needle in names:
            return 0
        if any(name.startswith(needle) for name in names):
            return 1
        return 2 if any(needle in name for name in names) else 3


def _unique(rows: list[dict], *keys: str) -> dict:
    pairs = [(tuple(row[key] for key in keys), row) for row in rows]
    counts = Counter(key for key, _ in pairs)
    return {key: row for key, row in pairs if counts[key] == 1}


def build_catalog(dataset: Dataset) -> dict[Kind, dict]:
    catalog: dict[Kind, dict] = {"character": {}, "work": {}, "trope": {}}
    has_demo = any(c.source_id == DEMO_SOURCE for c in dataset.characters.values())
    metadata = fictional_metadata() if has_demo else {}
    names = _unique(metadata.get("characters", []), "char_id")
    titles = _unique(metadata.get("works", []), "medium", "title_en")
    tropes = _unique(metadata.get("tropes", []), "name_en")
    for char_id, character in dataset.characters.items():
        entry = (
            names.get((character.source_char_id or character.char_id,), {})
            if character.source_id == DEMO_SOURCE
            else {}
        )
        key = character.internal_id
        catalog["character"][key] = Entry(
            "character",
            key,
            character.char_name,
            character.source_id,
            korean=entry.get("name_ko", ""),
            aliases=tuple(entry.get("aliases_ko", []) + entry.get("aliases_en", [])),
            work=character.work_key,
            medium=character.medium,
            tropes=len(dataset.character_to_tropes.get(char_id, ())),
        )
    for key, title in dataset.work_titles.items():
        ids = dataset.work_key_to_characters[key]
        source = dataset.characters[next(iter(ids))].source_id
        entry = titles.get((key.medium, title), {}) if source == DEMO_SOURCE else {}
        catalog["work"][key] = Entry(
            "work",
            key,
            title,
            source,
            korean=entry.get("title_ko", ""),
            year=entry.get("fictional_release_year"),
            medium=key.medium,
            characters=len(ids),
            tropes=len(set().union(*(dataset.analysis_trope_keys(id_) for id_ in ids))),
        )
    for (source, name), key in dataset.trope_ids.items():
        ids = dataset.trope_id_to_characters[key]
        entry = tropes.get((name,), {}) if source == DEMO_SOURCE else {}
        catalog["trope"][key] = Entry(
            "trope",
            key,
            name,
            source,
            korean=entry.get("name_ko", ""),
            characters=len(ids),
            works=len({dataset.characters[id_].work_key for id_ in ids}),
            media=frozenset(dataset.characters[id_].medium for id_ in ids),
        )
    return catalog


def search_catalog(
    entries, query: str, *, medium: Medium | None = None, sort: str = "이름"
) -> list[Entry]:
    needle = search_key(query)
    matches = []
    for entry in entries:
        if medium is not None and entry.medium not in (medium, None):
            continue
        rank = entry.rank(needle) if needle else 0
        if rank < 3:
            count = -(entry.characters or entry.tropes) if sort == "빈도" else 0
            matches.append(
                (rank, count, search_key(entry.label), str(entry.key), entry)
            )
    matches.sort(key=lambda item: item[:4])
    return [item[-1] for item in matches]
