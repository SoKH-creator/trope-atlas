import pytest
from synthetic_inputs import load_csv

from trope_atlas.data.search import (
    get_character_detail,
    get_group_detail,
    search_characters,
    search_groups,
)


@pytest.fixture
def dataset(tmp_path):
    path = tmp_path / "animated.csv"
    path.write_text(
        "feature,char_id,work,char_name\n"
        "Hero [A]+,2,Arc II,Arc\n"
        "Hero [A]+,2,Arc II,Arc\n"
        "Hero [A]+,1,Arc,Arc\n"
        "Hero,1,Arc,Arc\n"
        "Fallen Hero,3,The Arc,The Arc\n"
        "Heroic,4,arcade,Arcade\n"
        "hero,5,Arc,arc\n",
        encoding="utf-8",
    )
    return load_csv(path, medium="animated")


def test_character_rank_and_distinct_ids(dataset):
    results = search_characters(dataset, "  aRC ")
    assert [hit.char_id for hit in results.items] == ["1", "2", "5", "4", "3"]
    assert results.total == 5
    assert [(hit.char_name, hit.work, hit.medium) for hit in results.items[:2]] == [
        ("Arc", "Arc", "animated"),
        ("Arc", "Arc II", "animated"),
    ]
    assert (
        search_characters(dataset, "arc", offset=1, limit=2).items == results.items[1:3]
    )
    assert search_characters(dataset, "arc", offset=1, limit=2).total == 5
    detail = get_character_detail(dataset, "1", offset=1, limit=1)
    assert detail.character == results.items[0]
    assert detail.tropes.items == ("Hero [A]+",)
    assert detail.tropes.total == 2
    assert get_character_detail(dataset, "2").tropes.total == 1
    assert get_character_detail(dataset, "missing") is None


def test_work_and_trope_search_and_details(dataset):
    works = search_groups(dataset, "work", "ARC")
    assert [(hit.name, hit.character_count) for hit in works.items] == [
        ("Arc", 2),
        ("Arc II", 1),
        ("arcade", 1),
        ("The Arc", 1),
    ]
    tropes = search_groups(dataset, "trope", "hErO")
    assert [hit.name for hit in tropes.items] == [
        "Hero",
        "hero",
        "Hero [A]+",
        "Heroic",
        "Fallen Hero",
    ]
    literal = search_groups(dataset, "trope", "[a]+")
    assert [(hit.name, hit.character_count) for hit in literal.items] == [
        ("Hero [A]+", 2)
    ]
    assert search_groups(dataset, "trope", ".*").total == 0
    assert [
        c.char_id for c in get_group_detail(dataset, "work", "Arc").characters.items
    ] == [
        "1",
        "5",
    ]
    detail = get_group_detail(dataset, "trope", "Hero [A]+", offset=1, limit=1)
    assert detail.characters.total == 2
    assert [(c.char_id, c.work) for c in detail.characters.items] == [("2", "Arc II")]
    assert get_group_detail(dataset, "trope", "hero [a]+") is None


@pytest.mark.parametrize("query", ["", "  ", "missing"])
def test_empty_and_unmatched_searches(dataset, query):
    results = (
        search_characters(dataset, query),
        search_groups(dataset, "work", query),
        search_groups(dataset, "trope", query),
    )
    assert all(result.total == 0 and result.items == () for result in results)


def test_default_limit_and_trailing_page(tmp_path):
    path = tmp_path / "large.csv"
    path.write_text(
        "feature,char_id,work,char_name\n"
        + "".join(f"Common,{i:03},Shared,Character {i:03}\n" for i in range(105)),
        encoding="utf-8",
    )
    dataset = load_csv(path)
    assert len(search_characters(dataset, "character").items) == 100
    page = search_characters(dataset, "character", offset=100)
    assert page.total == 105
    assert len(page.items) == 5
    assert len(get_group_detail(dataset, "work", "Shared").characters.items) == 100
    assert (
        get_group_detail(dataset, "trope", "Common", offset=105).characters.items == ()
    )
