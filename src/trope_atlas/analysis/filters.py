from dataclasses import dataclass

from trope_atlas.data import Dataset, Medium, WorkKey


@dataclass(frozen=True, slots=True)
class AnalysisFilters:
    """Population criteria and an independent result-display threshold."""

    medium: Medium | None = None
    works: tuple[str, ...] = ()
    min_cooccurrence: int = 1
    work_keys: tuple[WorkKey, ...] | None = None

    def __post_init__(self) -> None:
        if self.min_cooccurrence < 1:
            raise ValueError("Minimum co-occurrence must be at least 1.")

    def scope(self, dataset: Dataset) -> frozenset[str] | None:
        """Return IDs for analysis, with None denoting the full dataset."""
        if self.medium is None and not self.works and self.work_keys is None:
            return None
        return dataset.scope(
            media=None if self.medium is None else (self.medium,),
            works=self.works or None,
            work_keys=self.work_keys,
        )

    def meets_minimum(self, cooccurrence_count: int) -> bool:
        return cooccurrence_count >= self.min_cooccurrence


def available_works(dataset: Dataset, medium: Medium | None) -> tuple[str, ...]:
    """Return exact F01 work keys available in the selected medium."""
    if medium is None:
        return tuple(sorted(dataset.work_to_characters))
    ids = dataset.medium_to_characters.get(medium, ())
    return tuple(sorted({dataset.characters[char_id].work for char_id in ids}))
