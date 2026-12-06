from collections import Counter
from fractions import Fraction
from itertools import combinations

import numpy as np
import pytest
from synthetic_inputs import load_csvs

from trope_atlas.analysis import (
    AnalysisFilters,
    analyze_association,
    analyze_frequent_pairs,
)
from trope_atlas.analysis.frequent_pairs import _top_indices


@pytest.fixture
def dataset(tmp_path):
    animated = tmp_path / "char_features_animated.csv"
    live = tmp_path / "char_features_live.csv"
    header = "feature,char_id,work,char_name\n"
    animated.write_text(
        header + "A,1,W,One\nB,1,W,One\nA,1,W,One\nA,2,X,Two\nB,2,X,Two\n"
        "A,3,X,Three\nC,3,X,Three\n",
        encoding="utf-8",
    )
    live.write_text(
        header + "B,4,W,Four\nC,4,W,Four\nD,5,Y,Five\nD,6,Y,Six\n",
        encoding="utf-8",
    )
    return load_csvs([animated, live])


def test_frequent_pair_metrics_and_filter_population(dataset):
    result = analyze_frequent_pairs(dataset)
    assert (result.character_count, result.observed_pair_count) == (6, 3)
    assert [
        (p.trope_a, p.trope_b, p.count_a, p.count_b, p.cooccurrence_count)
        for p in result.pairs
    ] == [("A", "B", 3, 3, 2), ("A", "C", 3, 2, 1), ("B", "C", 3, 2, 1)]
    assert [p.support for p in result.pairs] == pytest.approx([2 / 6, 1 / 6, 1 / 6])
    assert [p.lift for p in result.pairs] == pytest.approx([4 / 3, 1, 1])
    for options in ({"min_cooccurrence": 2}, {"min_support": 2 / 6}):
        filtered = analyze_frequent_pairs(dataset, **options)
        assert (filtered.character_count, filtered.observed_pair_count) == (6, 3)
        assert filtered.pairs == result.pairs[:1]
    assert not analyze_frequent_pairs(dataset, min_support=1).pairs


@pytest.mark.parametrize("sort_by", ["count", "support", "lift"])
def test_top_k_matches_python_reference_and_association(tmp_path, monkeypatch, sort_by):
    monkeypatch.setattr("trope_atlas.analysis.frequent_pairs._BLOCK_SIZE", 2)
    rows = ["AB"] * 260 + ["AC", "BC", "DE", "EF", "DF", "D"]
    path = tmp_path / "char_features_live.csv"
    path.write_text(
        "feature,char_id,work,char_name\n"
        + "".join(
            f"{trope},{i},Work,Name\n" for i, row in enumerate(rows) for trope in row
        ),
        encoding="utf-8",
    )
    dataset = load_csvs([path])
    counts = Counter(trope for row in rows for trope in row)
    pairs = Counter(pair for row in rows for pair in combinations(row, 2))
    n = len(rows)
    metrics = {
        "count": lambda pair: pairs[pair],
        "support": lambda pair: Fraction(pairs[pair], n),
        "lift": lambda pair: Fraction(
            pairs[pair] * n, counts[pair[0]] * counts[pair[1]]
        ),
    }
    expected = sorted(
        pairs, key=lambda pair: (-metrics[sort_by](pair), -pairs[pair], pair)
    )
    for limit in (1, 3, len(expected)):
        result = analyze_frequent_pairs(dataset, sort_by=sort_by, limit=limit)
        assert result.observed_pair_count == len(expected)
        assert [(pair.trope_a, pair.trope_b) for pair in result.pairs] == expected[
            :limit
        ]
        for pair in result.pairs:
            direct = analyze_association(dataset, pair.trope_a, pair.trope_b)
            assert (pair.count_a, pair.count_b) == (direct.count_a, direct.count_b)
            assert pair.cooccurrence_count == direct.cooccurrence_count
            assert pair.support == pytest.approx(direct.support)
            assert pair.lift == pytest.approx(direct.lift)
    assert analyze_frequent_pairs(dataset).pairs[0].cooccurrence_count == 260


def test_lift_resolves_float_collision_at_limit():
    counts = np.array([1_000_000_001, 1_000_000_000], dtype=np.int64)
    names = np.array([0, 1])
    denominators = counts + 1
    assert (counts / denominators)[0] == (counts / denominators)[1]
    # Swapping denominators gives equal-rounded ratios whose exact order
    # differs from the secondary count order when comparing above 1.
    assert _top_indices(names, names, denominators, counts, 1).tolist() == [1]


def test_media_work_empty_and_unknown_scopes(dataset):
    animated = analyze_frequent_pairs(
        dataset, scope=AnalysisFilters("animated").scope(dataset)
    )
    assert animated.character_count == 3
    assert animated.pairs[0].cooccurrence_count == 2
    work = analyze_frequent_pairs(
        dataset, scope=AnalysisFilters(works=("W",)).scope(dataset)
    )
    assert work.character_count == 2
    assert [(p.trope_a, p.trope_b) for p in work.pairs] == [("A", "B"), ("B", "C")]
    for scope, n in ((frozenset(), 0), (frozenset({"5", "6"}), 2)):
        result = analyze_frequent_pairs(dataset, scope=scope)
        assert (result.character_count, result.observed_pair_count, result.pairs) == (
            n,
            0,
            (),
        )
    with pytest.raises(ValueError, match="Unknown character"):
        analyze_frequent_pairs(dataset, scope=frozenset({"missing"}))


@pytest.mark.parametrize(
    "options",
    [
        {"min_cooccurrence": 0},
        {"min_cooccurrence": 1.5},
        {"min_cooccurrence": True},
        {"min_support": -0.1},
        {"min_support": 1.1},
        {"min_support": float("nan")},
        {"min_support": "0.1"},
        {"sort_by": "confidence"},
        {"limit": 0},
        {"limit": 2.5},
    ],
)
def test_rejects_invalid_options(dataset, options):
    with pytest.raises(ValueError):
        analyze_frequent_pairs(dataset, **options)
