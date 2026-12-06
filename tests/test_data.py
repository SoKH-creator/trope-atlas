from pathlib import Path
from zipfile import ZipFile

import pytest
from synthetic_inputs import load_aloha_zip, load_csv, load_csvs

from trope_atlas.data import DataLoadError

HEADER = "feature,char_id,work,char_name\n"
ANIMATED = "char_features_animated.csv"
LIVE = "char_features_live.csv"


def write_csv(path: Path, rows: str) -> Path:
    path.write_text(HEADER + rows, encoding="utf-8")
    return path


def test_example() -> None:
    example = Path(__file__).resolve().parents[1] / "examples" / "characters.csv"
    report = load_csv(example).report
    assert (report.character_count, report.work_count, report.trope_count) == (2, 2, 2)
    assert (report.raw_rows, report.duplicate_rows, report.mapping_count) == (3, 0, 3)


def test_combined_csv_indices_and_scope(tmp_path: Path) -> None:
    animated = write_csv(
        tmp_path / ANIMATED,
        "Hero,001,작품,이름\nHero,001,작품,이름\nhero,001,작품,이름\nHero,1,작품,이름\n",
    )
    live = write_csv(tmp_path / LIVE, "Hero,Nan,Nan,Nan\n Hero ,Nan,Nan,Nan\n")
    data = load_csvs([animated, live])
    assert set(data.characters) == {"001", "1", "Nan"}
    assert data.characters["001"].char_name == data.characters["1"].char_name == "이름"
    assert data.characters["Nan"].char_name == data.characters["Nan"].work == "Nan"
    assert data.characters["Nan"].medium == "live"
    assert data.characters["001"].medium == "animated"
    assert set(data.iter_mappings()) == {
        ("001", "Hero"),
        ("001", "hero"),
        ("1", "Hero"),
        ("Nan", "Hero"),
        ("Nan", " Hero "),
    }
    assert data.character_to_tropes["Nan"] == {"Hero", " Hero "}
    assert data.trope_to_characters["Hero"] == {"001", "1", "Nan"}
    assert data.work_to_characters["작품"] == {"001", "1"}
    assert data.medium_to_characters["animated"] == {"001", "1"}
    assert data.report.raw_rows == 6
    assert data.report.mapping_count == 5
    assert [item.duplicate_rows for item in data.report.sources] == [1, 0]
    assert data.scope() == {"001", "1", "Nan"}
    assert data.scope(media=["animated", "live"], works=["작품"]) == {"001", "1"}
    assert data.scope(works=["작품", "Nan"]) == data.scope()
    assert data.scope(media=["live"], works=["작품"]) == set()
    assert data.scope(works=["missing"]) == set()
    assert data.scope(media=[]) == data.scope(works=[]) == set()
    assert data.matching_characters(["Hero", "hero"]) == {"001"}
    assert data.matching_characters(["Hero"], scope=data.scope(media=["animated"])) == {
        "001",
        "1",
    }
    assert data.matching_characters(["Hero", "missing"]) == set()
    assert data.matching_characters(["Hero"], scope=frozenset()) == set()
    assert data.matching_characters([], scope=data.scope(works=["Nan"])) == {"Nan"}
    assert data.matching_characters([], scope=frozenset({"Nan", "imaginary"})) == {
        "Nan"
    }
    assert data.matching_characters([]) == data.scope()


def test_explicit_medium_and_cross_file_duplicate(tmp_path: Path) -> None:
    original = write_csv(tmp_path / ANIMATED, "A,01,W,N\n")
    arbitrary = write_csv(tmp_path / "copy-animated.csv", "A,01,W,N\n")
    assert load_csv(arbitrary).characters["01"].medium == "unknown"
    data = load_csvs([original, arbitrary], media=[None, "animated"])
    assert data.report.duplicate_rows == 1
    with pytest.raises(DataLoadError, match="filename identifies"):
        load_csv(original, medium="live")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "missing required columns"),
        ("char_id,work,char_name\n", "missing required columns: feature"),
        (HEADER + "A,1,W\n", "wrong number"),
        (HEADER + "A,,W,N\n", "empty or blank char_id"),
        (HEADER + "A,1,  ,N\n", "empty or blank work"),
        (HEADER + "A,1,W,\n", "empty or blank char_name"),
        (HEADER + " ,1,W,N\n", "empty or blank feature"),
        (HEADER + "A,1,W,N\nB,1,W,Different\n", "inconsistent metadata"),
        (HEADER + "A,1,W,N\nB,1,Different,N\n", "inconsistent metadata"),
        (HEADER.rstrip() + ",feature\n", "duplicate CSV column"),
        (HEADER + '"unclosed,1,W,N\n', "unexpected end of data"),
    ],
)
def test_invalid_csv(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "input.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(DataLoadError, match=message):
        load_csv(path)


def test_header_only_and_empty_source_selection(tmp_path: Path) -> None:
    path = write_csv(tmp_path / "empty.csv", "")
    for data in (load_csv(path), load_csvs([])):
        assert data.scope() == set()
        assert data.matching_characters(["missing"]) == set()
        assert not data.characters
        assert list(data.iter_mappings()) == []
        assert data.report.raw_rows == data.report.mapping_count == 0


def test_csv_encoding_and_size(tmp_path: Path) -> None:
    path = tmp_path / "input.csv"
    path.write_bytes((HEADER + "한글,007,W,N\n").encode("utf-8-sig"))
    assert load_csv(path).character_to_tropes["007"] == {"한글"}
    with pytest.raises(DataLoadError, match="exceeds"):
        load_csv(path, max_csv_bytes=2)
    path.write_bytes(b"\xff")
    with pytest.raises(DataLoadError, match="decode"):
        load_csv(path)


def test_cross_media_id_conflict_in_csv_and_zip(tmp_path: Path) -> None:
    animated = write_csv(tmp_path / ANIMATED, "A,001,W,N\n")
    live = write_csv(tmp_path / LIVE, "B,001,W,N\n")
    with pytest.raises(DataLoadError, match="conflicts across media"):
        load_csvs([animated, live])
    path = tmp_path / "raw_data.zip"
    with ZipFile(path, "w") as archive:
        archive.write(animated, ANIMATED)
        archive.write(live, LIVE)
    with pytest.raises(DataLoadError, match="conflicts across media"):
        load_aloha_zip(path)


def test_zip_members_read_in_place(tmp_path: Path) -> None:
    path = tmp_path / "raw_data.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(f"nested/{ANIMATED}", HEADER + "A,001,W,N\n")
        archive.writestr(LIVE, HEADER + "A,002,W,N\n")
        archive.writestr("ignored.csv", b"\xff")
    assert load_aloha_zip(path).scope() == {"001", "002"}
    assert load_aloha_zip(path, media=["live"]).scope() == {"002"}
    assert load_aloha_zip(path, media=[]).scope() == set()
    assert list(tmp_path.iterdir()) == [path]


def test_zip_missing_and_ambiguous_members(tmp_path: Path) -> None:
    path = tmp_path / "raw_data.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(ANIMATED, HEADER)
    with pytest.raises(DataLoadError, match=f"missing ZIP member {LIVE}"):
        load_aloha_zip(path)
    with ZipFile(path, "a") as archive:
        archive.writestr(f"nested/{ANIMATED}", HEADER)
    with pytest.raises(DataLoadError, match="duplicate or ambiguous"):
        load_aloha_zip(path, media=["animated"])
    with ZipFile(path, "w") as archive:
        archive.writestr(ANIMATED, HEADER)
        with pytest.warns(UserWarning, match="Duplicate name"):
            archive.writestr(ANIMATED, HEADER)
    with pytest.raises(DataLoadError, match="duplicate or ambiguous"):
        load_aloha_zip(path, media=["animated"])


def test_zip_bad_archive_member_encoding_size_and_crc(tmp_path: Path) -> None:
    path = tmp_path / "raw_data.zip"
    path.write_bytes(b"not a zip")
    with pytest.raises(DataLoadError, match="zip file"):
        load_aloha_zip(path)
    with ZipFile(path, "w") as archive:
        archive.writestr(ANIMATED, b"\xff")
        archive.writestr(LIVE, HEADER + "A,002,W,N\n")
    with pytest.raises(DataLoadError, match="decode"):
        load_aloha_zip(path, media=["animated"])
    with pytest.raises(DataLoadError, match="exceeds"):
        load_aloha_zip(path, media=["live"], max_csv_bytes=10)
    path.write_bytes(path.read_bytes().replace(b"A,002,W,N", b"B,002,W,N"))
    with pytest.raises(DataLoadError, match="CRC"):
        load_aloha_zip(path, media=["live"])
