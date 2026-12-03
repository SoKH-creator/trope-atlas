import pytest

from trope_atlas.analysis import AnalysisFilters, analyze_expansion
from trope_atlas.data import load_csvs
from trope_atlas.data.search import get_evidence_characters


@pytest.fixture
def dataset(tmp_path):
    sources = {
        "animated": [("1", "One", "ABCD"), ("2", "One", "ABBC"), ("4", "Two", "AD")],
        "live": [("3", "One", "AB"), ("5", "Two", "BD"), ("6", "Two", "CE")],
    }
    paths = []
    for medium, characters in sources.items():
        path = tmp_path / f"char_features_{medium}.csv"
        rows = "".join(
            f"{trope},{char_id},{work},Name {char_id}\n"
            for char_id, work, tropes in characters
            for trope in tropes
        )
        path.write_text("feature,char_id,work,char_name\n" + rows, encoding="utf-8")
        paths.append(path)
    return load_csvs(paths)


def test_pair_and_next_expansion(dataset):
    pair = analyze_expansion(dataset, ["B", "A", "B"])
    assert pair == analyze_expansion(dataset, ["A", "B"])
    assert (pair.selected_tropes, pair.character_count, pair.matching_count) == (
        ("A", "B"),
        6,
        3,
    )
    c, d = pair.candidates
    assert (c.trope, c.count, c.expected) == ("C", 2, 1.5)
    assert (c.support, c.confidence, c.lift) == pytest.approx((1 / 3, 2 / 3, 4 / 3))
    assert (d.trope, d.count, d.expected) == ("D", 1, 1.5)
    assert (d.support, d.confidence, d.lift) == pytest.approx((1 / 6, 1 / 3, 2 / 3))

    triple = analyze_expansion(dataset, ["A", "B", "C"])
    assert triple.matching_count == 2
    (d,) = triple.candidates
    assert (d.trope, d.count, d.confidence, d.lift) == ("D", 1, 0.5, 1)


def test_scope_threshold_and_sort(dataset):
    filters = AnalysisFilters("animated", ("One",))
    scope = filters.scope(dataset)
    result = analyze_expansion(dataset, "AB", scope=scope)
    assert (
        result.matching_count
        == get_evidence_characters(dataset, "AB", scope=scope).total
        == 2
    )
    assert result.character_count == 2
    assert result.candidates[0].lift == result.candidates[1].lift == 1
    assert [row.trope for row in result.candidates] == ["C", "D"]
    strict = analyze_expansion(dataset, "AB", scope=scope, min_cooccurrence=2)
    assert strict.matching_count == result.matching_count
    assert strict.candidates == result.candidates[:1]

    assert [
        x.trope for x in analyze_expansion(dataset, "A", sort_by="count").candidates
    ] == ["B", "C", "D"]
    assert analyze_expansion(dataset, "A", sort_by="confidence").candidates == (
        analyze_expansion(dataset, "A", sort_by="count").candidates
    )
    assert analyze_expansion(dataset, "A").candidates[0].trope == "B"


def test_empty_results(dataset):
    empty = analyze_expansion(dataset, "AB", scope=frozenset())
    assert (empty.character_count, empty.matching_count, empty.candidates) == (0, 0, ())
    assert not analyze_expansion(dataset, "AE").matching_count
    complete = analyze_expansion(dataset, "ABCD")
    assert complete.matching_count == 1
    assert complete.candidates == ()


@pytest.mark.parametrize(
    ("tropes", "options", "message"),
    [
        ("", {}, "at least one trope"),
        ("AZ", {"scope": frozenset()}, "Unknown trope"),
        ("A", {"scope": frozenset({"missing"})}, "Unknown character ID"),
        ("A", {"min_cooccurrence": 0}, "at least 1"),
        ("A", {"sort_by": "unknown"}, "Unknown expansion sort"),
    ],
)
def test_invalid_expansion_inputs(dataset, tropes, options, message):
    with pytest.raises(ValueError, match=message):
        analyze_expansion(dataset, tropes, **options)
