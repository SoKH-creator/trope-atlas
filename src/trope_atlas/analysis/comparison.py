from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from trope_atlas.analysis.association import AssociationResult, analyze_association
from trope_atlas.data import Dataset, Medium, WorkKey

type Work = tuple[Medium, str]


@dataclass(frozen=True, slots=True)
class ScopeSummary:
    association: AssociationResult
    evidence_by_work: tuple[tuple[Work, int], ...]
    evidence_by_work_key: tuple[tuple[WorkKey, int], ...] = ()

    @property
    def top_share(self) -> float | None:
        if not self.evidence_by_work:
            return None
        return self.evidence_by_work[0][1] / self.association.cooccurrence_count


def summarize_scope(
    dataset: Dataset, a: str, b: str, ids: frozenset[str]
) -> ScopeSummary:
    association = analyze_association(dataset, a, b, scope=ids)
    counts: Counter[WorkKey] = Counter()
    for char_id in dataset.matching_characters((a, b), scope=ids):
        character = dataset.characters[char_id]
        counts[character.work_key] += 1
    ranked = tuple(
        sorted(
            counts.items(),
            key=lambda item: (
                -item[1],
                item[0].medium,
                dataset.work_titles[item[0]],
                item[0],
            ),
        )
    )
    legacy = tuple(
        ((key.medium, dataset.work_titles[key]), count) for key, count in ranked
    )
    return ScopeSummary(association, legacy, ranked)


def work_scope(dataset: Dataset, works: Iterable[Work | WorkKey]) -> frozenset[str]:
    selections = tuple(works)
    keys = [work for work in selections if isinstance(work, WorkKey)]
    legacy = [work for work in selections if not isinstance(work, WorkKey)]
    return dataset.scope(work_keys=keys).union(
        *(dataset.scope(media=(medium,), works=(title,)) for medium, title in legacy)
    )
