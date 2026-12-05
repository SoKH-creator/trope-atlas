"""Sparse, stable-ID inputs and two independent D5 analyses."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from hashlib import sha256
from importlib.metadata import version
from math import sqrt

import numpy as np
from scipy.sparse import csr_matrix

from trope_atlas.data import Dataset

SEED = 42
SVD_COMPONENTS = 50
UMAP_NEIGHBORS = 15
UMAP_MIN_DIST = 0.1
TSNE_LIMIT = 250
TSNE_ITERATIONS = 1000
TSNE_MAX_PERPLEXITY = 30.0
MAP_VERSION = "svd-umap-nndescent-v1"


@dataclass(frozen=True, slots=True)
class Embedding:
    points: tuple[tuple[str, float, float], ...] = ()
    reason: str | None = None
    excluded: int = 0
    components: int | None = None
    neighbors: int | None = None
    perplexity: float | None = None


@dataclass(frozen=True, slots=True)
class Similarity:
    character_id: str
    cosine: float | None
    jaccard: float | None
    shared: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AxisGroup:
    x: Fraction
    y: Fraction
    members: tuple[str, ...]


class CharacterVectors:
    def __init__(self, dataset: Dataset) -> None:
        dataset.require_current_permission()
        self.dataset = dataset
        self.ids = tuple(sorted(c.internal_id for c in dataset.characters.values()))
        self.features = tuple(sorted(dataset.trope_id_to_characters))
        self.feature_hash = sha256("\n".join(self.features).encode()).hexdigest()
        self.keys = {key: dataset.resolve_character_id(key) for key in self.ids}
        self.rows = {key: i for i, key in enumerate(self.ids)}
        columns = {key: i for i, key in enumerate(self.features)}
        indices = []
        offsets = [0]
        self.tropes = {}
        for key, local in self.keys.items():
            source = dataset.characters[local].source_id
            tropes = frozenset(
                dataset.trope_ids[source, name]
                for name in dataset.character_to_tropes.get(local, ())
            )
            self.tropes[key] = tropes
            indices.extend(sorted(columns[trope] for trope in tropes))
            offsets.append(len(indices))
        self.matrix = csr_matrix(
            (np.ones(len(indices), dtype=np.float32), indices, offsets),
            shape=(len(self.ids), len(self.features)),
        )
        dataset.require_current_permission()

    def scoped_ids(self, scope: Iterable[str] | None) -> tuple[str, ...]:
        scope = None if scope is None else frozenset(scope)
        return tuple(
            key for key, local in self.keys.items() if scope is None or local in scope
        )

    def similar(self, key: str, ids: Iterable[str]) -> tuple[Similarity, ...]:
        self.dataset.require_current_permission()
        selected = self.tropes[key]
        matches = []
        for other in dict.fromkeys(ids):
            if other == key:
                continue
            tropes = self.tropes[other]
            shared = selected & tropes
            product = len(selected) * len(tropes)
            union = len(selected) + len(tropes) - len(shared)
            matches.append(
                Similarity(
                    other,
                    len(shared) / sqrt(product) if product else None,
                    len(shared) / union if union else None,
                    tuple(sorted(shared)),
                )
            )
        matches.sort(
            key=lambda row: (
                row.cosine is None,
                -(row.cosine or 0),
                row.jaccard is None,
                -(row.jaccard or 0),
                row.character_id,
            )
        )
        self.dataset.require_current_permission()
        return tuple(matches)

    def compare(
        self, ids: Iterable[str], x: Iterable[str], y: Iterable[str]
    ) -> tuple[AxisGroup, ...]:
        self.dataset.require_current_permission()
        x, y = frozenset(x), frozenset(y)
        unknown = (x | y) - set(self.features)
        if unknown:
            raise KeyError(min(unknown))
        if not x or not y:
            return ()
        groups = {}
        for key in dict.fromkeys(ids):
            tropes = self.tropes[key]
            coordinate = (
                Fraction(len(tropes & x), len(x)),
                Fraction(len(tropes & y), len(y)),
            )
            groups.setdefault(coordinate, []).append(key)
        result = tuple(
            AxisGroup(*coord, tuple(sorted(members)))
            for coord, members in sorted(groups.items())
        )
        self.dataset.require_current_permission()
        return result

    def _nonempty_rows(self, ids: Iterable[str]):
        keys = tuple(key for key in ids if self.tropes[key])
        return keys, self.matrix[[self.rows[key] for key in keys]]

    def map_identity(self, fingerprint: str) -> tuple:
        return (
            fingerprint,
            self.feature_hash,
            MAP_VERSION,
            SEED,
            SVD_COMPONENTS,
            UMAP_NEIGHBORS,
            UMAP_MIN_DIST,
            "euclidean",
            "random",
            _library_versions(),
        )

    def subset_identity(self, fingerprint: str, ids: tuple[str, ...]) -> tuple:
        return (
            fingerprint,
            self.feature_hash,
            ids,
            "barnes-hut-tsne-v1",
            SEED,
            TSNE_LIMIT,
            TSNE_ITERATIONS,
            TSNE_MAX_PERPLEXITY,
            "cosine",
            "random",
            "auto",
            _library_versions(),
        )

    def fit_map(self) -> Embedding:
        from sklearn.decomposition import TruncatedSVD
        from threadpoolctl import threadpool_limits
        from umap import UMAP

        self.dataset.require_current_permission()
        keys, matrix = self._nonempty_rows(self.ids)
        excluded = len(self.ids) - len(keys)
        if (
            len(keys) < 3
            or matrix.shape[1] < 2
            or len({self.tropes[k] for k in keys}) < 2
        ):
            return Embedding(
                reason="지도에 서로 다른 기록과 3명 이상의 유효 캐릭터가 필요합니다.",
                excluded=excluded,
            )
        components = min(SVD_COMPONENTS, matrix.shape[0] - 1, matrix.shape[1])
        neighbors = min(UMAP_NEIGHBORS, len(keys) - 1)
        with threadpool_limits(limits=1):
            reduced = TruncatedSVD(
                n_components=components, random_state=SEED
            ).fit_transform(matrix)
            points = UMAP(
                n_components=2,
                n_neighbors=neighbors,
                min_dist=UMAP_MIN_DIST,
                metric="euclidean",
                init="random",
                random_state=SEED,
                n_jobs=1,
                force_approximation_algorithm=True,
            ).fit_transform(reduced)
        result = self._embedding(
            keys, points, excluded, components=components, neighbors=neighbors
        )
        self.dataset.require_current_permission()
        return result

    def fit_subset(self, ids: Iterable[str]) -> Embedding:
        from sklearn.manifold import TSNE
        from threadpoolctl import threadpool_limits

        self.dataset.require_current_permission()
        ids = tuple(sorted(set(ids)))
        if len(ids) > TSNE_LIMIT:
            return Embedding(reason=f"상세 탐색 범위를 {TSNE_LIMIT}명 이하로 줄이세요.")
        keys, matrix = self._nonempty_rows(ids)
        excluded = len(ids) - len(keys)
        if len(keys) < 3 or len({self.tropes[k] for k in keys}) < 2:
            return Embedding(
                reason="상세 탐색에 서로 다른 기록과 3명 이상의 유효 캐릭터가 필요합니다.",
                excluded=excluded,
            )
        perplexity = min(TSNE_MAX_PERPLEXITY, (len(keys) - 1) / 3)
        with threadpool_limits(limits=1):
            points = TSNE(
                n_components=2,
                metric="cosine",
                init="random",
                perplexity=perplexity,
                random_state=SEED,
                n_jobs=1,
                method="barnes_hut",
                max_iter=TSNE_ITERATIONS,
                learning_rate="auto",
            ).fit_transform(matrix)
        result = self._embedding(keys, points, excluded, perplexity=perplexity)
        self.dataset.require_current_permission()
        return result

    @staticmethod
    def _embedding(keys, points, excluded, **parameters) -> Embedding:
        finite = np.isfinite(points).all(axis=1)
        return Embedding(
            tuple(
                (key, float(x), float(y))
                for key, (x, y), valid in zip(keys, points, finite, strict=True)
                if valid
            ),
            reason=None if finite.any() else "유효한 좌표를 계산할 수 없습니다.",
            excluded=excluded + int((~finite).sum()),
            **parameters,
        )


@cache
def _library_versions() -> tuple[str, ...]:
    return tuple(
        version(name)
        for name in (
            "scikit-learn",
            "umap-learn",
            "numpy",
            "scipy",
            "numba",
            "llvmlite",
            "pynndescent",
            "threadpoolctl",
        )
    )
