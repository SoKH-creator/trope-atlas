from pathlib import Path

import pytest
from synthetic_inputs import load_csv, load_csvs

from trope_atlas.analysis import AssociationResult, analyze_association
from trope_atlas.data import Dataset

HEADER = "feature,char_id,work,char_name\n"


@pytest.fixture
def dataset(tmp_path: Path) -> Dataset:
    animated = tmp_path / "char_features_animated.csv"
    live = tmp_path / "char_features_live.csv"
    animated.write_text(
        HEADER
        + "A,1,W,One\nA,1,W,One\nB,1,W,One\nA,2,W,Two\nB,2,W,Two\n"
        + "A,3,X,Three\nB,3,X,Three\nA,4,X,Four\nC,5,W,Five\n",
        encoding="utf-8",
    )
    live.write_text(
        HEADER + "B,6,W,Six\nB,7,W,Seven\nC,8,W,Eight\nC,9,X,Nine\nC,10,X,Ten\n",
        encoding="utf-8",
    )
    return load_csvs([animated, live])


def test_full_dataset_includes_single_trope_characters_and_deduplicates(dataset):
    assert dataset.report.duplicate_rows == 1
    assert analyze_association(dataset, "A", "B") == AssociationResult(
        "A", "B", 10, 4, 5, 3, 2, 0.3, 1.5, 0.75, 0.6
    )


def test_reversing_pair_preserves_symmetric_metrics(dataset):
    assert analyze_association(dataset, "B", "A") == AssociationResult(
        "B", "A", 10, 5, 4, 3, 2, 0.3, 1.5, 0.6, 0.75
    )


def test_positive_marginals_with_no_cooccurrence(dataset):
    assert analyze_association(dataset, "A", "C") == AssociationResult(
        "A", "C", 10, 4, 4, 0, 1.6, 0, 0, 0, 0
    )


def test_scope_uses_medium_and_work(dataset):
    scope = dataset.scope(media=["animated"], works=["W"])
    assert analyze_association(dataset, "A", "B", scope=scope) == AssociationResult(
        "A", "B", 3, 2, 2, 2, 4 / 3, 2 / 3, 1.5, 1, 1
    )


def test_zero_marginal_in_scope(dataset):
    scope = dataset.scope(media=["live"], works=["W"])
    assert analyze_association(dataset, "A", "B", scope=scope) == AssociationResult(
        "A", "B", 3, 0, 2, 0, 0, 0, None, None, 0
    )


def test_empty_scope(dataset):
    assert analyze_association(
        dataset, "A", "B", scope=frozenset()
    ) == AssociationResult("A", "B", 0, 0, 0, 0, None, None, None, None, None)


def test_empty_dataset_has_no_valid_pair(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text(HEADER, encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown trope"):
        analyze_association(load_csv(path), "A", "B")


@pytest.mark.parametrize(("a", "b"), [("A", "b"), (" A", "B")])
def test_unknown_tropes_use_exact_names(dataset, a, b):
    with pytest.raises(ValueError, match="Unknown trope"):
        analyze_association(dataset, a, b)


def test_equal_tropes_are_rejected(dataset):
    with pytest.raises(ValueError, match="distinct"):
        analyze_association(dataset, "A", "A")


def test_unknown_scope_ids_are_rejected(dataset):
    with pytest.raises(ValueError, match="Unknown character ID"):
        analyze_association(dataset, "A", "B", scope=frozenset({"1", "01"}))
