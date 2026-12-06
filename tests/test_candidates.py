from collections import Counter
from itertools import combinations
from math import prod

import pytest

from trope_atlas.analysis.candidates import (
    CandidateSettings,
    analyze_candidates,
    equivalent_candidates,
    work_distribution,
)
from trope_atlas.data import demo, load_csvs


@pytest.fixture(scope="module")
def demo_dataset():
    return load_csvs(demo.DEMO_V2_FILES, media=demo.DEMO_MEDIA)


@pytest.mark.parametrize(
    ("thresholds", "expected"),
    [
        ((1, 0, 0, 1), (4518, 61381, 235617)),
        ((15, 0.001, 1.25, 3), (426, 1186, 833)),
        ((30, 0.002, 1.5, 5), (185, 323, 163)),
        ((50, 0.005, 2, 8), (66, 79, 32)),
    ],
)
def test_demo_v2_independent_counts(demo_dataset, thresholds, expected):
    count, support, lift, works = thresholds
    settings = CandidateSettings(
        min_count=count,
        min_support=support,
        min_lift=lift,
        min_works=works,
        result_limit=None,
    )
    result = analyze_candidates(demo_dataset, settings=settings)
    counts = Counter(len(candidate.tropes) for candidate in result.candidates)
    assert result.complete and len(result.searched_tropes) == 100
    assert (counts[2], counts[3], counts[4]) == expected


def test_demo_v2_named_candidates(demo_dataset):
    dataset = demo_dataset
    names = {
        label: dataset.stable_trope_id(row["name_en"])
        for row in demo.fictional_metadata(demo.DEMO_V2_SOURCE)["tropes"]
        for label in (row["name_en"], row["name_ko"])
    }

    def find(result, *labels):
        keys = tuple(sorted(names[label] for label in labels))
        return next(row for row in result.candidates if row.tropes == keys)

    base = analyze_candidates(dataset)
    chain = ("정의 중시", "강경한 집행", "법 집행자", "전투 선호")
    for size, count, works in ((2, 226, 102), (3, 150, 81), (4, 107, 65)):
        row = find(base, *chain[:size])
        assert (row.count, row.work_count) == (count, works)
        assert row.support == count / 1200
    assert row.lift == pytest.approx(49.261, abs=0.001)
    settings = CandidateSettings(
        sizes=(2,),
        min_count=1,
        min_support=0,
        min_lift=0,
        min_works=1,
        result_limit=None,
    )
    unrestricted = analyze_candidates(dataset, settings=settings)
    row = find(unrestricted, "안경 착용", "악기 연주")
    assert (row.count, row.expected, row.lift) == (120, 120, 1)
    row = find(unrestricted, "유일한 생존자", "Loss of Homeland")
    assert (row.count, row.expected) == (2, 0.175)
    assert row.lift == pytest.approx(2 / 0.175)
    assert all(
        item.tropes != row.tropes
        for item in analyze_candidates(
            dataset, settings=CandidateSettings(sizes=(2,), min_count=5)
        ).candidates
    )
    for medium, count, expected in (("animated", 132, 72), ("live", 48, 28.8)):
        result = analyze_candidates(
            dataset, scope=dataset.scope(media=(medium,)), settings=settings
        )
        row = find(result, "근접 전투 능력", "위험 감수")
        assert result.population == 600
        assert (row.count, row.expected) == (count, expected)
        assert row.lift == pytest.approx(count / expected)
    distribution = work_distribution(
        dataset, dataset.trope_postings(names["범죄 조직원"])
    )
    assert sorted(distribution.values(), reverse=True) == [7, 5, 4, 3, 3, 2]


def test_small_brute_force_and_limits(tmp_path):
    path = tmp_path / "test.csv"
    path.write_text(
        "feature,char_id,work,char_name\n"
        + "".join(
            f"{trope},{index},W{index % 2},C{index}\n"
            for index, labels in enumerate(
                ("ABCD", "ABCD", "AB", "AB", "C", "D", "EF", "EF")
            )
            for trope in labels + labels[0]
        ),
        encoding="utf-8",
    )
    from pytest import MonkeyPatch
    from synthetic_inputs import register_synthetic

    with MonkeyPatch.context() as monkeypatch:
        register_synthetic(monkeypatch, path)
        dataset = load_csvs([path])
        settings = CandidateSettings(
            min_count=1, min_support=0, min_lift=0, min_works=1
        )
        result = analyze_candidates(dataset, settings=settings)
        assert result == analyze_candidates(dataset, settings=settings)
        expected = {}
        keys = sorted(dataset.trope_id_to_characters)
        for size in settings.sizes:
            for combination in combinations(keys, size):
                members = {
                    character
                    for character in dataset.characters
                    if set(combination)
                    <= {
                        dataset.stable_trope_id(label)
                        for label in dataset.character_to_tropes[character]
                    }
                }
                if members:
                    marginals = [
                        len(dataset.trope_id_to_characters[key]) for key in combination
                    ]
                    expected[combination] = (
                        len(members),
                        len(members) * 8 ** (size - 1) / prod(marginals),
                    )
        assert {
            row.tropes: (row.count, row.lift) for row in result.candidates
        } == expected

        def ids(labels):
            return tuple(sorted(dataset.stable_trope_id(key) for key in labels))

        selected = next(row for row in result.candidates if row.tropes == ids("AC"))
        equivalents = equivalent_candidates(dataset, selected, result.candidates, None)
        assert {row.tropes for row in equivalents} == {
            ids("ABC"),
            ids("ACD"),
            ids("ABCD"),
        }
        assert expected[ids("EF")][0] == selected.count
        assert ids("EF") not in {row.tropes for row in equivalents}
        # AB has lift 2, yet its ABC extension has lift 32/12.
        triple = analyze_candidates(
            dataset,
            settings=CandidateSettings(
                sizes=(3,), min_count=2, min_support=0.25, min_lift=2.5, min_works=2
            ),
        )
        assert ids("ABC") in {row.tropes for row in triple.candidates}
        bounded = analyze_candidates(
            dataset,
            settings=CandidateSettings(
                min_count=1, min_support=0, min_lift=0, min_works=1, result_limit=2
            ),
        )
        assert bounded.complete and bounded.candidates == result.candidates[:2]
        partial = analyze_candidates(dataset, settings=CandidateSettings(visit_limit=1))
        assert not partial.complete and partial.visited == 1
        assert analyze_candidates(dataset, scope=frozenset()).population == 0
        with pytest.raises(ValueError):
            analyze_candidates(dataset, scope=frozenset({"unknown"}))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sizes": ()},
        {"sizes": (3, 2)},
        {"sizes": (2, 2)},
        {"min_support": 1.1},
        {"min_lift": float("nan")},
        {"min_count": True},
        {"visit_limit": 0},
        {"result_limit": 0},
        {"trope_limit": -1},
    ],
)
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        CandidateSettings(**kwargs)
