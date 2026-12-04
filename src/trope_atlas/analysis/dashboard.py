from collections import Counter
from dataclasses import dataclass, field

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
    _canonical_counts: tuple[int, int] | None = field(default=None, kw_only=True)

    @property
    def work_count(self) -> int:
        return (
            self._canonical_counts[0]
            if self._canonical_counts
            else self.report.work_count
        )

    @property
    def trope_count(self) -> int:
        return (
            self._canonical_counts[1]
            if self._canonical_counts
            else self.report.trope_count
        )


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
            character = dataset.characters[char_id]
            names = dataset.character_to_tropes[char_id]
            if dataset.canonical:
                works.add(character.work_key)
                character_tropes = {
                    dataset.trope_ids[character.source_id, name] for name in names
                }
            else:
                works.add(character.work)
                character_tropes = names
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
    canonical_counts = None
    if dataset.canonical:
        canonical_counts = (
            len(dataset.work_key_to_characters),
            len(dataset.trope_id_to_characters),
        )
    return DatasetSummary(
        dataset.report, tuple(by_medium), _canonical_counts=canonical_counts
    )
