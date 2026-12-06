"""Scoped Eclat over binary character postings."""

from collections import Counter
from dataclasses import dataclass
from heapq import nsmallest
from numbers import Integral, Real

from trope_atlas.data import Dataset, WorkKey

ECLAT_VERSION = "eclat-1"


@dataclass(frozen=True, slots=True)
class CandidateSettings:
    sizes: tuple[int, ...] = (2, 3, 4)
    min_count: int = 15
    min_support: float = 0.001
    min_lift: float = 1.25
    min_works: int = 3
    trope_limit: int = 160
    visit_limit: int = 2_000_000
    result_limit: int | None = 5_000

    def __post_init__(self) -> None:
        if (
            not isinstance(self.sizes, tuple)
            or not self.sizes
            or any(
                type(size) is not int or size not in (2, 3, 4) for size in self.sizes
            )
            or tuple(sorted(set(self.sizes))) != self.sizes
        ):
            raise ValueError("Sizes must be an increasing subset of (2, 3, 4).")
        for value in (
            self.min_count,
            self.min_works,
            self.trope_limit,
            self.visit_limit,
            1 if self.result_limit is None else self.result_limit,
        ):
            if isinstance(value, bool) or not isinstance(value, Integral) or value < 1:
                raise ValueError("Counts and limits must be positive integers.")
        for value, maximum in (
            (self.min_support, 1),
            (self.min_lift, float("inf")),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not 0 <= value <= maximum
                or value == float("inf")
            ):
                raise ValueError("Invalid support or lift threshold.")


@dataclass(frozen=True, slots=True)
class Candidate:
    tropes: tuple[str, ...]
    count: int
    support: float
    expected: float
    lift: float
    work_count: int
    max_work_share: float


@dataclass(frozen=True, slots=True)
class CandidateResult:
    population: int
    available_tropes: int
    searched_tropes: tuple[str, ...]
    visited: int
    pruned: int
    matched: int
    complete: bool
    last_visited: tuple[str, ...]
    candidates: tuple[Candidate, ...]


def work_distribution(dataset: Dataset, members: frozenset[str]) -> Counter[WorkKey]:
    return Counter(dataset.characters[member].work_key for member in members)


def equivalent_candidates(
    dataset: Dataset,
    selected: Candidate,
    candidates: tuple[Candidate, ...],
    scope: frozenset[str] | None,
) -> tuple[Candidate, ...]:
    """Find retained strict subsets/supersets with exactly the same support set."""
    keys = set(selected.tropes)
    support = dataset.matching_characters(selected.tropes, scope=scope)
    return tuple(
        candidate
        for candidate in candidates
        if candidate.count == selected.count
        and (keys < set(candidate.tropes) or keys > set(candidate.tropes))
        and dataset.matching_characters(candidate.tropes, scope=scope) == support
    )


def analyze_candidates(
    dataset: Dataset,
    *,
    scope: frozenset[str] | None = None,
    settings: CandidateSettings = CandidateSettings(),
) -> CandidateResult:
    """Explore stable IDs in deterministic depth-first order within the scoped population.

    Scope uses Dataset character keys (e.g. AnalysisFilters.scope or a D6 time slice).
    Rank by count descending then stable IDs. A visit is one scoped prefix test,
    including singletons. The result cap is applied to that rank across all visits.
    """
    dataset.require_current_permission()
    if scope is not None and not scope <= dataset.characters.keys():
        raise ValueError("Scope contains unknown character IDs.")
    population = len(dataset.characters) if scope is None else len(scope)
    postings = {}
    for key, members in dataset.trope_id_to_characters.items():
        scoped = members if scope is None else members & scope
        if scoped:
            postings[key] = scoped
    ranked = sorted(postings, key=lambda key: (-len(postings[key]), key))
    keys = tuple(sorted(ranked[: settings.trope_limit]))
    sizes = settings.sizes
    visited = pruned = matched = 0
    complete = True
    last = ()
    work_by_character = {
        key: dataset.characters[key].work_key
        for key in (dataset.characters if scope is None else scope)
    }
    max_size = max(sizes)

    def walk(prefix, start, support, marginal_product):
        nonlocal visited, pruned, matched, complete, last
        for index in range(start, len(keys)):
            if visited == settings.visit_limit:
                complete = False
                return
            key = keys[index]
            combination = (*prefix, key)
            last = combination
            visited += 1
            members = postings[key] if support is None else support & postings[key]
            count = len(members)
            if count < settings.min_count or count / population < settings.min_support:
                pruned += 1
                continue
            size = len(combination)
            denominator = marginal_product * len(postings[key])
            lift = count * population ** (size - 1) / denominator
            eligible = size in sizes and lift >= settings.min_lift
            works = (
                Counter(work_by_character[member] for member in members)
                if eligible or (size < max_size and settings.min_works > 1)
                else None
            )
            if works is not None and len(works) < settings.min_works:
                pruned += 1
                continue
            if eligible:
                matched += 1
                yield Candidate(
                    combination,
                    count,
                    count / population,
                    denominator / population ** (size - 1),
                    lift,
                    len(works),
                    max(works.values()) / count,
                )
            if size < max_size:
                yield from walk(combination, index + 1, members, denominator)
                if not complete:
                    return

    def rank(candidate):
        return -candidate.count, candidate.tropes

    found = walk((), 0, None, 1)
    rows = (
        sorted(found, key=rank)
        if settings.result_limit is None
        else nsmallest(settings.result_limit, found, key=rank)
    )
    dataset.require_current_permission()
    return CandidateResult(
        population,
        len(postings),
        keys,
        visited,
        pruned,
        matched,
        complete,
        last,
        tuple(rows),
    )
