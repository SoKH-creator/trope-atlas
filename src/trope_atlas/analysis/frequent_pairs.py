from dataclasses import dataclass
from fractions import Fraction
from numbers import Integral, Real
from typing import Literal

import numpy as np
from scipy.sparse import csr_matrix

from trope_atlas.data import Dataset

type FrequentPairSort = Literal["count", "support", "lift"]

_BLOCK_SIZE = 256


def _top_indices(a, b, counts, denominators, limit: int):
    if denominators is None:
        return np.lexsort((b, a, -counts))[:limit]

    scores = -(counts / denominators)
    order = np.lexsort((b, a, -counts, scores))
    if not order.size:
        return order
    ranked = scores[order]
    boundary = ranked.searchsorted(ranked[min(limit, order.size) - 1], side="right")
    left = order[: boundary - 1]
    right = order[1:boundary]
    tied = (ranked[: boundary - 1] == ranked[1:boundary]) & (
        (counts[left] != counts[right]) | (denominators[left] != denominators[right])
    )
    left, right = left[tied], right[tied]
    left_gcd = np.gcd(counts[left], denominators[left])
    right_gcd = np.gcd(counts[right], denominators[right])
    collisions = (counts[left] // left_gcd != counts[right] // right_gcd) | (
        denominators[left] // left_gcd != denominators[right] // right_gcd
    )
    # A float tie can conceal different rational values. Preserve the
    # secondary ordering with a stable exact sort only in affected groups.
    for score in np.unique(scores[left[collisions]]):
        start, stop = (
            ranked.searchsorted(score),
            ranked.searchsorted(score, side="right"),
        )
        order[start:stop] = sorted(
            order[start:stop],
            key=lambda index: Fraction(-int(counts[index]), int(denominators[index])),
        )
    return order[:limit]


@dataclass(frozen=True, slots=True)
class FrequentPair:
    """An observed undirected edge with canonically ordered trope names."""

    trope_a: str
    trope_b: str
    count_a: int
    count_b: int
    cooccurrence_count: int
    support: float
    lift: float


@dataclass(frozen=True, slots=True)
class FrequentPairsResult:
    character_count: int
    observed_pair_count: int
    pairs: tuple[FrequentPair, ...]


def analyze_frequent_pairs(
    dataset: Dataset,
    *,
    scope: frozenset[str] | None = None,
    min_cooccurrence: int = 1,
    min_support: float = 0.0,
    sort_by: FrequentPairSort = "count",
    limit: int = 100,
) -> FrequentPairsResult:
    """Return exact top pairs and the unfiltered number of observed pairs.

    None uses all characters. Unknown scope IDs raise ValueError. Support is
    a fraction in [0, 1]. Rank by the requested metric descending, then by
    count descending and by the two canonical names ascending.
    """
    for label, value in (("Minimum co-occurrence", min_cooccurrence), ("Limit", limit)):
        if isinstance(value, bool) or not isinstance(value, Integral) or value < 1:
            raise ValueError(f"{label} must be a positive integer.")
    if (
        isinstance(min_support, bool)
        or not isinstance(min_support, Real)
        or not 0 <= min_support <= 1
    ):
        raise ValueError("Minimum support must be a fraction in [0, 1].")
    if sort_by not in ("count", "support", "lift"):
        raise ValueError(f"Unknown frequent pair sort: {sort_by!r}")

    char_ids = dataset.characters if scope is None else scope
    if scope is not None:
        for char_id in scope:
            if char_id not in dataset.characters:
                raise ValueError(f"Unknown character ID in scope: {char_id!r}")
    character_count = len(char_ids)
    if not character_count:
        return FrequentPairsResult(character_count, 0, ())

    names = sorted(
        {name for char_id in char_ids for name in dataset.analysis_trope_keys(char_id)}
    )
    if len(names) < 2:
        return FrequentPairsResult(character_count, 0, ())
    columns = {name: index for index, name in enumerate(names)}
    indices = []
    offsets = [0]
    for char_id in char_ids:
        indices.extend(columns[name] for name in dataset.analysis_trope_keys(char_id))
        offsets.append(len(indices))
    matrix = csr_matrix(
        (np.ones(len(indices), dtype=np.int64), indices, offsets),
        shape=(character_count, len(names)),
    )
    del indices, offsets
    by_trope = matrix.tocsc()
    frequencies = np.diff(by_trope.indptr).astype(np.int64)

    # Support and count have the same ordering within a fixed population.
    # Keep only each block's top K and merge it into the running top K.
    top = np.empty(
        0,
        dtype=[
            ("a", np.intp),
            ("b", np.intp),
            ("count", np.int64),
            ("denominator", np.int64),
        ],
    )
    observed = 0
    for start in range(0, len(names), _BLOCK_SIZE):
        block = (by_trope[:, start : start + _BLOCK_SIZE].T @ matrix).tocoo()
        left = block.row + start
        upper = (left < block.col) & (block.data > 0)
        observed += int(np.count_nonzero(upper))
        keep = (
            upper
            & (block.data >= min_cooccurrence)
            & (block.data / character_count >= min_support)
        )
        a, b, counts = left[keep], block.col[keep], block.data[keep]
        if not counts.size:
            continue
        denominators = frequencies[a] * frequencies[b] if sort_by == "lift" else None
        best = _top_indices(a, b, counts, denominators, limit)
        candidates = np.empty(best.size, dtype=top.dtype)
        candidates["a"], candidates["b"] = a[best], b[best]
        candidates["count"] = counts[best]
        candidates["denominator"] = 1 if denominators is None else denominators[best]
        top = np.concatenate((top, candidates))
        top = top[
            _top_indices(
                top["a"],
                top["b"],
                top["count"],
                top["denominator"] if sort_by == "lift" else None,
                limit,
            )
        ]

    pairs = []
    for a, b, count, _ in top:
        count_a, count_b = int(frequencies[a]), int(frequencies[b])
        count = int(count)
        pairs.append(
            FrequentPair(
                names[a],
                names[b],
                count_a,
                count_b,
                count,
                count / character_count,
                count * character_count / (count_a * count_b),
            )
        )
    return FrequentPairsResult(character_count, observed, tuple(pairs))
