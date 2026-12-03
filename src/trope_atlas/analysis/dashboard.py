from collections import Counter
from dataclasses import dataclass

from trope_atlas.data import Dataset, LoadReport, Medium


@dataclass(frozen=True, slots=True)
class MediumSummary:
    medium: Medium
    raw_rows: int
    character_count: int
    work_count: int
    trope_count: int
    mapping_count: int


@dataclass(frozen=True, slots=True)
class DatasetSummary:
    report: LoadReport
    by_medium: tuple[MediumSummary, ...]


def summarize_dataset(dataset: Dataset) -> DatasetSummary:
    """Summarize dataset totals and observed media without expanding mappings."""
    raw_rows: Counter[Medium] = Counter()
    for source in dataset.report.sources:
        raw_rows[source.medium] += source.raw_rows

    by_medium = []
    for medium in sorted(raw_rows.keys() | dataset.medium_to_characters.keys()):
        character_ids = dataset.medium_to_characters.get(medium, frozenset())
        works = set()
        tropes = set()
        mapping_count = 0
        for char_id in character_ids:
            works.add(dataset.characters[char_id].work)
            character_tropes = dataset.character_to_tropes[char_id]
            tropes.update(character_tropes)
            mapping_count += len(character_tropes)
        by_medium.append(
            MediumSummary(
                medium=medium,
                raw_rows=raw_rows[medium],
                character_count=len(character_ids),
                work_count=len(works),
                trope_count=len(tropes),
                mapping_count=mapping_count,
            )
        )
    return DatasetSummary(dataset.report, tuple(by_medium))
