"""Store-backed counterparts of the existing pure analysis functions."""

from collections.abc import Callable, Iterable
from dataclasses import asdict, fields, replace
from functools import cache
from importlib.metadata import version
from inspect import getfile
from pathlib import Path

import networkx as nx

from trope_atlas.data import Dataset, LoadReport, SourceReport, SQLiteStore
from trope_atlas.visualization.network import (
    DEFAULT_LAYOUT_SEED,
    LAYOUT_ALGORITHM,
    layout_positions,
)

from .association import AssociationResult, analyze_association
from .cache import ResultCache, digest, require_snapshot
from .dashboard import DatasetSummary, MediumSummary, SourceSummary, summarize_dataset
from .expansion import (
    ExpansionCandidate,
    ExpansionResult,
    ExpansionSort,
    analyze_expansion,
)
from .filters import AnalysisFilters
from .frequent_pairs import (
    FrequentPair,
    FrequentPairSort,
    FrequentPairsResult,
    analyze_frequent_pairs,
)


@cache
def _implementation(function: Callable) -> str:
    # Universal newline conversion keeps the version stable across checkouts.
    return digest(Path(getfile(function)).read_text(encoding="utf-8"))


def _summary(value: dict) -> DatasetSummary:
    report = dict(value["report"])
    report["sources"] = tuple(SourceReport(**row) for row in report["sources"])
    return DatasetSummary(
        LoadReport(**report),
        tuple(MediumSummary(**row) for row in value["by_medium"]),
        _canonical_counts=tuple(value["_canonical_counts"]),
        by_source=tuple(SourceSummary(**row) for row in value["by_source"]),
    )


class StoreAnalysis:
    """Bind results to the dataset and fingerprint acquired by load_snapshot."""

    def __init__(
        self,
        store: SQLiteStore,
        dataset: Dataset,
        fingerprint: str,
        *,
        enabled: bool = True,
    ) -> None:
        self.dataset = dataset
        self.fingerprint = fingerprint
        self.cache = ResultCache(store, enabled=enabled)

    @classmethod
    def load(cls, store: SQLiteStore, *, enabled: bool = True) -> "StoreAnalysis":
        return cls(store, *store.load_snapshot(), enabled=enabled)

    def validate(self) -> None:
        require_snapshot(self.fingerprint, self.cache.store.fingerprint())

    def _scope(self, scope: frozenset[str] | None, filters: AnalysisFilters) -> dict:
        return {
            "character_ids": None
            if scope is None
            else sorted(
                self.dataset.characters[char_id].internal_id for char_id in scope
            ),
            "medium": filters.medium,
            "works": sorted(set(filters.works)),
            "work_keys": None
            if filters.work_keys is None
            else [[key.medium, key.work_id] for key in sorted(set(filters.work_keys))],
            "min_cooccurrence": filters.min_cooccurrence,
        }

    def _resolve[R](
        self,
        kind: str,
        function: Callable,
        params: dict,
        compute: Callable[[], R],
        decode: Callable[[dict], R],
        models: tuple[type, ...],
        *,
        rows: Callable[[R], int],
        seed: int | None = None,
        dependencies: tuple = (),
        encode: Callable[[R], dict] = asdict,
    ) -> R:
        return self.cache.resolve(
            fingerprint=self.fingerprint,
            kind=kind,
            api=_implementation(StoreAnalysis._resolve),
            algorithm=digest([_implementation(function), dependencies]),
            output=digest(
                [
                    [model.__name__, [(f.name, str(f.type)) for f in fields(model)]]
                    for model in models
                ]
            ),
            params=params,
            compute=compute,
            encode=lambda result: (encode(result), rows(result)),
            decode=decode,
            seed=seed,
        )

    def summary(self) -> DatasetSummary:
        return self._resolve(
            "dataset_summary",
            summarize_dataset,
            {},
            lambda: summarize_dataset(self.dataset),
            _summary,
            (DatasetSummary, LoadReport, SourceReport, MediumSummary, SourceSummary),
            rows=lambda result: len(result.by_medium),
        )

    def association(
        self,
        a: str,
        b: str,
        *,
        filters: AnalysisFilters = AnalysisFilters(),
    ) -> AssociationResult:
        scope = filters.scope(self.dataset)
        keys = tuple(map(self.dataset.stable_trope_id, (a, b)))
        result = self._resolve(
            "analysis_result",
            analyze_association,
            {"scope": self._scope(scope, filters), "direction": keys},
            lambda: analyze_association(self.dataset, *keys, scope=scope),
            lambda value: AssociationResult(**value),
            (AssociationResult,),
            rows=lambda _: 1,
        )

        return replace(result, trope_a=a, trope_b=b)

    def frequent_pairs(
        self,
        *,
        filters: AnalysisFilters = AnalysisFilters(),
        min_support: float = 0.0,
        sort_by: FrequentPairSort = "count",
        limit: int = 100,
    ) -> FrequentPairsResult:
        scope = filters.scope(self.dataset)
        return self._resolve(
            "trope_pair_counts",
            analyze_frequent_pairs,
            {
                "scope": self._scope(scope, filters),
                "min_support": min_support,
                "sort_by": sort_by,
                "limit": limit,
            },
            lambda: analyze_frequent_pairs(
                self.dataset,
                scope=scope,
                min_cooccurrence=filters.min_cooccurrence,
                min_support=min_support,
                sort_by=sort_by,
                limit=limit,
            ),
            self._decode_pairs,
            (FrequentPairsResult, FrequentPair),
            rows=lambda result: len(result.pairs),
            encode=self._encode_pairs,
            dependencies=(version("numpy"), version("scipy")),
        )

    def _encode_pairs(self, result: FrequentPairsResult) -> dict:
        return asdict(
            replace(
                result,
                pairs=tuple(
                    self._ordered_pair(pair, self.dataset.stable_trope_id)
                    for pair in result.pairs
                ),
            )
        )

    def _decode_pairs(self, value: dict) -> FrequentPairsResult:
        return FrequentPairsResult(
            value["character_count"],
            value["observed_pair_count"],
            tuple(
                self._ordered_pair(FrequentPair(**row), self.dataset.resolve_trope_key)
                for row in value["pairs"]
            ),
        )

    @staticmethod
    def _ordered_pair(pair: FrequentPair, key: Callable[[str], str]) -> FrequentPair:
        a, b = key(pair.trope_a), key(pair.trope_b)
        if a < b:
            return replace(pair, trope_a=a, trope_b=b)
        return replace(
            pair, trope_a=b, trope_b=a, count_a=pair.count_b, count_b=pair.count_a
        )

    def expansion(
        self,
        tropes: Iterable[str],
        *,
        filters: AnalysisFilters = AnalysisFilters(),
        sort_by: ExpansionSort = "lift",
    ) -> ExpansionResult:
        scope = filters.scope(self.dataset)
        selected = sorted(set(map(self.dataset.stable_trope_id, tropes)))
        return self._resolve(
            "frequent_combinations",
            analyze_expansion,
            {
                "scope": self._scope(scope, filters),
                "tropes": selected,
                "sort_by": sort_by,
            },
            lambda: analyze_expansion(
                self.dataset,
                selected,
                scope=scope,
                min_cooccurrence=filters.min_cooccurrence,
                sort_by=sort_by,
            ),
            lambda value: ExpansionResult(
                tuple(value["selected_tropes"]),
                value["character_count"],
                value["matching_count"],
                tuple(ExpansionCandidate(**row) for row in value["candidates"]),
            ),
            (ExpansionResult, ExpansionCandidate),
            rows=lambda result: len(result.candidates),
        )

    def positions(
        self,
        graph: nx.Graph,
        *,
        seed: int = DEFAULT_LAYOUT_SEED,
        filters: AnalysisFilters = AnalysisFilters(),
        limit: int | None = None,
    ) -> dict[str, tuple[float, float]]:
        return self._resolve(
            "network_layout",
            layout_positions,
            {
                "nodes": sorted(graph.nodes),
                "edges": sorted(sorted(edge) for edge in graph.edges),
                "layout_algorithm": LAYOUT_ALGORITHM,
                "scope": self._scope(filters.scope(self.dataset), filters),
                "limit": limit,
            },
            lambda: layout_positions(graph, seed=seed),
            lambda value: {node: tuple(xy) for node, xy in value.items()},
            (),
            rows=len,
            seed=seed,
            encode=dict,
            dependencies=(version("networkx"), version("numpy"), version("scipy")),
        )
