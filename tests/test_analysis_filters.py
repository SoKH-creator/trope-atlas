import pytest

from trope_atlas.analysis import AnalysisFilters, analyze_association, available_works
from trope_atlas.data import load_csvs


@pytest.fixture
def dataset(tmp_path):
    sources = {
        "animated": "A,a,Shared,Alex\nB,a,Shared,Alex\nA,b,Other,Alex\n",
        "live": "B,c,Shared,Alex\nB,d,Live Only,Drew\n",
        "unknown": "A,e,Unclassified,Eli\n",
    }
    paths = []
    for medium, rows in sources.items():
        path = tmp_path / f"{medium}.csv"
        path.write_text("feature,char_id,work,char_name\n" + rows, encoding="utf-8")
        paths.append(path)
    return load_csvs(paths, media=sources)


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (AnalysisFilters(), None),
        (AnalysisFilters("animated"), {"a", "b"}),
        (AnalysisFilters("live"), {"c", "d"}),
        (AnalysisFilters("unknown"), {"e"}),
        (AnalysisFilters(works=("Shared",)), {"a", "c"}),
        (AnalysisFilters(works=("Shared", "Other")), {"a", "b", "c"}),
        (AnalysisFilters("live", ("Shared", "Other")), {"c"}),
        (AnalysisFilters("live", ("Other",)), set()),
    ],
)
def test_scope(dataset, filters, expected):
    assert filters.scope(dataset) == expected


def test_available_works_use_exact_shared_keys(dataset):
    assert available_works(dataset, None) == (
        "Live Only",
        "Other",
        "Shared",
        "Unclassified",
    )
    assert available_works(dataset, "animated") == ("Other", "Shared")
    assert available_works(dataset, "live") == ("Live Only", "Shared")
    assert available_works(dataset, "unknown") == ("Unclassified",)


def test_threshold_only_qualifies_scoped_result(dataset):
    overall = analyze_association(dataset, "A", "B")
    assert overall.character_count == 5
    assert overall.expected == pytest.approx(1.8)
    assert overall.support == pytest.approx(0.2)
    assert overall.lift == pytest.approx(1 / 1.8)

    filters = AnalysisFilters(works=("Shared",))
    scoped = analyze_association(dataset, "A", "B", scope=filters.scope(dataset))
    assert (scoped.character_count, scoped.count_a, scoped.count_b) == (2, 1, 2)
    assert scoped.cooccurrence_count == 1
    assert (scoped.expected, scoped.support, scoped.lift) == (1, 0.5, 1)
    assert not filters.meets_minimum(0)
    assert filters.meets_minimum(1)
    stricter = AnalysisFilters(works=("Shared",), min_cooccurrence=2)
    assert not stricter.meets_minimum(1)
    assert stricter.meets_minimum(2)
    assert (
        analyze_association(dataset, "A", "B", scope=stricter.scope(dataset)) == scoped
    )
    with pytest.raises(ValueError, match="at least 1"):
        AnalysisFilters(min_cooccurrence=0)

    empty = AnalysisFilters("unknown", ("Other",))
    result = analyze_association(dataset, "A", "B", scope=empty.scope(dataset))
    assert result.character_count == result.cooccurrence_count == 0
    assert result.expected is result.support is result.lift is None
