import pytest

from trope_atlas.analysis import AnalysisFilters, analyze_association
from trope_atlas.data import load_csvs
from trope_atlas.data.search import get_evidence_characters


@pytest.fixture
def dataset(tmp_path):
    sources = {
        "animated": [
            ("03", "Alex", "Alpha", "ABC"),
            ("01", "Alex", "Alpha", "ABBC"),
            ("02", "alex", "Beta", "AB"),
            ("04", "Bea", "Beta", "A"),
        ],
        "live": [
            ("05", "Alex", "Alpha", "AB"),
            ("06", "Bea", "Gamma", "D"),
        ],
    }
    paths = []
    for medium, characters in sources.items():
        path = tmp_path / f"char_features_{medium}.csv"
        rows = [
            f"{trope},{char_id},{work},{name}\n"
            for char_id, name, work, tropes in characters
            for trope in tropes
        ]
        path.write_text(
            "feature,char_id,work,char_name\n" + "".join(rows), encoding="utf-8"
        )
        paths.append(path)
    return load_csvs(paths)


def test_exact_intersection_and_page_order(dataset):
    def ids(page):
        return [character.char_id for character in page.items]

    pair = get_evidence_characters(dataset, ["A", "B"])
    assert pair.total == analyze_association(dataset, "A", "B").cooccurrence_count == 4
    assert ids(pair) == ["01", "03", "05", "02"]

    triple = get_evidence_characters(dataset, ["A", "B", "C"])
    assert ids(triple) == ["01", "03"]
    assert triple == get_evidence_characters(dataset, iter(["C", "B", "A", "B"]))

    for offset, expected in [(0, ["01", "03"]), (2, ["05", "02"]), (4, [])]:
        page = get_evidence_characters(dataset, ["A", "B"], offset=offset, limit=2)
        assert page.total == 4
        assert ids(page) == expected


def test_scope_and_threshold(dataset):
    filters = AnalysisFilters("animated", ("Alpha", "Beta"))
    scope = filters.scope(dataset)
    page = get_evidence_characters(dataset, ["A", "B"], scope=scope)
    assert {character.char_id for character in page.items} == {"01", "02", "03"}
    assert (
        page.total
        == analyze_association(dataset, "A", "B", scope=scope).cooccurrence_count
    )
    strict = AnalysisFilters("animated", ("Alpha", "Beta"), min_cooccurrence=4)
    assert filters.meets_minimum(page.total)
    assert not strict.meets_minimum(page.total)
    assert page == get_evidence_characters(
        dataset, ["A", "B"], scope=strict.scope(dataset)
    )

    assert get_evidence_characters(dataset, ["A", "B"], scope=None).total == 4
    assert get_evidence_characters(dataset, ["A", "B"], scope=frozenset()).total == 0
    assert get_evidence_characters(dataset, ["A", "D"]).items == ()


@pytest.mark.parametrize(
    ("tropes", "options", "message"),
    [
        ([], {}, "at least one"),
        (["A", "missing"], {"scope": frozenset()}, "Unknown trope"),
        (["A"], {"scope": frozenset({"missing"})}, "Unknown character"),
        (["A"], {"offset": -1}, "offset"),
        (["A"], {"limit": 0}, "limit"),
    ],
)
def test_invalid_evidence_inputs(dataset, tropes, options, message):
    with pytest.raises(ValueError, match=message):
        get_evidence_characters(dataset, tropes, **options)
