from collections import Counter
from dataclasses import dataclass

from trope_atlas.analysis.association import AssociationResult, analyze_association
from trope_atlas.data import Dataset, Medium

type Work = tuple[Medium, str]


@dataclass(frozen=True, slots=True)
class ScopeSummary:
    association: AssociationResult
    evidence_by_work: tuple[tuple[Work, int], ...]

    @property
    def top_share(self) -> float | None:
        if not self.evidence_by_work:
            return None
        return self.evidence_by_work[0][1] / self.association.cooccurrence_count


def summarize_scope(
    dataset: Dataset, a: str, b: str, ids: frozenset[str]
) -> ScopeSummary:
    association = analyze_association(dataset, a, b, scope=ids)
    counts: Counter[Work] = Counter()
    for char_id in dataset.matching_characters((a, b), scope=ids):
        character = dataset.characters[char_id]
        counts[character.medium, character.work] += 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ScopeSummary(association, tuple(ranked))


def work_scope(dataset: Dataset, works: list[Work]) -> frozenset[str]:
    return frozenset().union(
        *(dataset.scope(media=(medium,), works=(title,)) for medium, title in works)
    )
