from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from trope_atlas.analysis.filters import AnalysisFilters
from trope_atlas.data import Dataset

type ExpansionSort = Literal["lift", "count", "confidence"]


@dataclass(frozen=True, slots=True)
class ExpansionCandidate:
    trope: str
    count: int
    expected: float
    support: float
    confidence: float
    lift: float


@dataclass(frozen=True, slots=True)
class ExpansionResult:
    selected_tropes: tuple[str, ...]
    character_count: int
    matching_count: int
    candidates: tuple[ExpansionCandidate, ...]


def analyze_expansion(
    dataset: Dataset,
    tropes: Iterable[str],
    *,
    scope: frozenset[str] | None = None,
    min_cooccurrence: int = 1,
    sort_by: ExpansionSort = "lift",
) -> ExpansionResult:
    """Rank observed additions to the intersection of the selected exact names.

    None uses the full dataset. An empty scope or intersection has no candidates.
    Empty selections, unknown names or scope IDs, and invalid filters raise ValueError.
    """
    filters = AnalysisFilters(min_cooccurrence=min_cooccurrence)
    if sort_by not in ("lift", "count", "confidence"):
        raise ValueError(f"Unknown expansion sort: {sort_by!r}")
    try:
        selected = {dataset.resolve_trope_key(trope) for trope in tropes}
    except KeyError as error:
        raise ValueError(f"Unknown trope: {error.args[0]!r}") from error
    names = tuple(sorted(selected))
    if not names:
        raise ValueError("Choose at least one trope.")
    if scope is not None:
        for char_id in scope:
            if char_id not in dataset.characters:
                raise ValueError(f"Unknown character ID in scope: {char_id!r}")

    population = len(dataset.characters) if scope is None else len(scope)
    matches = dataset.matching_characters(names, scope=scope)
    counts: Counter[str] = Counter()
    for char_id in matches:
        counts.update(dataset.analysis_trope_keys(char_id) - selected)

    candidates = []
    for trope, count in counts.items():
        if not filters.meets_minimum(count):
            continue
        postings = dataset.trope_postings(trope)
        frequency = len(postings) if scope is None else len(postings & scope)
        candidates.append(
            ExpansionCandidate(
                trope=trope,
                count=count,
                expected=len(matches) * frequency / population,
                support=count / population,
                confidence=count / len(matches),
                lift=count * population / (len(matches) * frequency),
            )
        )
    candidates.sort(key=lambda item: (-getattr(item, sort_by), -item.count, item.trope))
    return ExpansionResult(names, population, len(matches), tuple(candidates))
