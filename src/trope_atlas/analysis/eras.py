"""Work-start chronology, scoped AND trends and adjacent-era Eclat comparisons."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from fractions import Fraction

from trope_atlas.data import Dataset, WorkKey
from trope_atlas.data.demo import DEMO_SOURCES, fictional_metadata
from trope_atlas.data.identity import stable_id

from .candidates import (
    Candidate,
    CandidateResult,
    CandidateSettings,
    analyze_candidates,
    work_distribution,
)

ERA_VERSION = "era-1"
MAX_NODES = 20
MAX_ERAS = 40
MAX_VISITS = 200_000
MAX_EDGES = 160
DEFAULT_SETTINGS = CandidateSettings(min_count=6, min_works=2, visit_limit=20_000)


@dataclass(frozen=True, slots=True)
class WorkYear:
    year: int
    fictional: bool
    evidence: tuple[str, ...]


def resolve_years(
    dataset: Dataset, metadata=None, *, work_keys=None
) -> dict[WorkKey, WorkYear]:
    """Resolve only exact stable works from sealed demo data or reviewed metadata."""
    dataset.require_current_permission()
    keys_to_check = (
        dataset.work_key_to_characters
        if work_keys is None
        else {key: dataset.work_key_to_characters[key] for key in work_keys}
    )
    sources = (
        {character.source_id for character in dataset.characters.values()}
        if work_keys is None
        else {
            dataset.characters[next(iter(members))].source_id
            for members in keys_to_check.values()
        }
    )
    years = {}
    for source in sources.intersection(DEMO_SOURCES):
        rows = fictional_metadata(source)["works"]
        keys = Counter((row["medium"], row["title_en"]) for row in rows)
        for row in rows:
            medium, title = row["medium"], row["title_en"]
            year = row.get("fictional_release_year")
            key = WorkKey(medium, stable_id("work", source, medium, title))
            if keys[medium, title] == 1 and key in keys_to_check and _year(year):
                years[key] = WorkYear(year, True, (source,))
    if metadata is not None:
        for key, members in keys_to_check.items():
            source = dataset.characters[next(iter(members))].source_id
            if source in DEMO_SOURCES:
                continue
            rows = [
                row
                for row in metadata.verified_metadata(key.work_id)
                if row["field_name"] == "work_start_year" and row["evidence_ids"]
            ]
            values = {row["value_text"] for row in rows}
            if len(values) == 1:
                value = next(iter(values))
                if isinstance(value, str) and value.isascii() and value.isdecimal():
                    year = int(value)
                    if _year(year):
                        proofs = tuple(
                            sorted({p for row in rows for p in row["evidence_ids"]})
                        )
                        years[key] = WorkYear(year, False, proofs)
    dataset.require_current_permission()
    return years


def _year(value):
    return type(value) is int and 1000 <= value <= 9999


@dataclass(frozen=True, slots=True)
class Era:
    decade: int
    start: int
    end: int
    members: frozenset[str]
    works: int

    @property
    def label(self):
        return f"{self.start}–{self.end}"


@dataclass(frozen=True, slots=True)
class Chronology:
    eras: tuple[Era, ...]
    by_year: dict[int, frozenset[str]]
    unknown: frozenset[str]
    outside: frozenset[str]
    population: int


def chronology(
    dataset: Dataset,
    years: dict[WorkKey, WorkYear],
    scope: frozenset[str],
    period: tuple[int, int] | None = None,
    coverage: tuple[int, int] | None = None,
) -> Chronology:
    dataset.require_current_permission()
    if period and (not all(map(_year, period)) or period[0] > period[1]):
        raise ValueError("Enter a valid inclusive year range.")
    observed_years = [item.year for item in years.values()]
    bounds = coverage or (
        (min(observed_years) // 10 * 10, max(observed_years) // 10 * 10 + 9)
        if observed_years
        else None
    )
    if period is not None:
        bounds = (
            (max(bounds[0], period[0]), min(bounds[1], period[1])) if bounds else period
        )
    unknown, outside = set(), set()
    grouped = defaultdict(set)
    for member in scope:
        work = dataset.characters[member].work_key
        evidence = years.get(work)
        if evidence is None:
            unknown.add(member)
        elif bounds is None or not bounds[0] <= evidence.year <= bounds[1]:
            outside.add(member)
        else:
            grouped[evidence.year].add(member)
    eras = []
    if bounds is not None and bounds[0] <= bounds[1]:
        start, end = bounds
        for decade in range(start // 10 * 10, end + 1, 10):
            first, last = max(start, decade), min(end, decade + 9)
            members = frozenset().union(
                *(grouped.get(y, ()) for y in range(first, last + 1))
            )
            eras.append(
                Era(
                    decade,
                    first,
                    last,
                    members,
                    len(work_distribution(dataset, members)),
                )
            )
    return Chronology(
        tuple(eras),
        {year: frozenset(grouped[year]) for year in sorted(grouped)},
        frozenset(unknown),
        frozenset(outside),
        len(scope),
    )


@dataclass(frozen=True, slots=True)
class Trend:
    era: Era
    members: frozenset[str]
    works: int
    max_work_share: float | None

    @property
    def count(self):
        return len(self.members) if self.era.members else None

    @property
    def character_share(self):
        return len(self.members) / len(self.era.members) if self.era.members else None

    @property
    def work_share(self):
        return self.works / self.era.works if self.era.works else None


def trends(
    dataset: Dataset, timeline: Chronology, combinations: tuple[tuple[str, ...], ...]
):
    dataset.require_current_permission()
    result = []
    for combination in combinations:
        series = []
        for era in timeline.eras:
            members = dataset.matching_characters(combination, scope=era.members)
            works = work_distribution(dataset, members)
            share = max(works.values()) / len(members) if works else None
            series.append(Trend(era, members, len(works), share))
        result.append(tuple(series))
    dataset.require_current_permission()
    return tuple(result)


def discover_eras(dataset: Dataset, timeline: Chronology, settings=DEFAULT_SETTINGS):
    dataset.require_current_permission()
    populated = [era for era in timeline.eras if era.members]
    if len(populated) > MAX_ERAS:
        raise ValueError(
            f"Select a period covering at most {MAX_ERAS} populated decades."
        )
    bounded = replace(
        settings,
        visit_limit=min(settings.visit_limit, MAX_VISITS // max(1, len(populated))),
        result_limit=min(settings.result_limit or MAX_NODES, MAX_NODES),
    )
    result = {
        era.decade: analyze_candidates(dataset, scope=era.members, settings=bounded)
        for era in populated
    }
    return bounded, result


@dataclass(frozen=True, slots=True)
class EraEdge:
    earlier: tuple[int, tuple[str, ...]]
    later: tuple[int, tuple[str, ...]]
    common: tuple[str, ...]
    earlier_only: tuple[str, ...]
    later_only: tuple[str, ...]
    similarity: Fraction


@dataclass(frozen=True, slots=True)
class Relations:
    pairs: int
    positive: int
    edges: tuple[EraEdge, ...]

    def select(self, threshold: Fraction):
        if not 0 <= threshold <= 1:
            raise ValueError("Similarity must be between zero and one.")
        eligible = tuple(edge for edge in self.edges if edge.similarity >= threshold)
        return len(eligible), eligible[:MAX_EDGES]


def compare_eras(results: dict[int, CandidateResult]) -> Relations:
    pairs = 0
    edges = []
    for era, earlier in sorted(results.items()):
        later = results.get(era + 10)
        if later is None:
            continue
        pairs += len(earlier.candidates) * len(later.candidates)
        postings: dict[str, list[Candidate]] = defaultdict(list)
        for candidate in later.candidates:
            for trope in candidate.tropes:
                postings[trope].append(candidate)
        for source in earlier.candidates:
            left = set(source.tropes)
            targets = {item for trope in left for item in postings[trope]}
            for target in targets:
                right = set(target.tropes)
                common = left & right
                edges.append(
                    EraEdge(
                        (era, source.tropes),
                        (era + 10, target.tropes),
                        tuple(sorted(common)),
                        tuple(sorted(left - right)),
                        tuple(sorted(right - left)),
                        Fraction(len(common), len(left | right)),
                    )
                )
    edges.sort(key=lambda edge: (-edge.similarity, edge.earlier, edge.later))
    return Relations(pairs, len(edges), tuple(edges))
