from synthetic_inputs import load_csv, load_csvs

from trope_atlas.analysis import MediumSummary, summarize_dataset

HEADER = "feature,char_id,work,char_name\n"


def test_summary_deduplicates_within_and_across_media(tmp_path) -> None:
    animated = tmp_path / "char_features_animated.csv"
    live = tmp_path / "char_features_live.csv"
    unknown = tmp_path / "other.csv"
    animated.write_text(
        HEADER + "A,001,Shared,N\nA,001,Shared,N\nB,001,Shared,N\nA,1,Shared,M\n",
        encoding="utf-8",
    )
    live.write_text(HEADER + "A,2,Shared,N\n", encoding="utf-8")
    unknown.write_text(HEADER + "C,3,Other,N\n", encoding="utf-8")
    dataset = load_csvs([animated, live, unknown, animated])

    summary = summarize_dataset(dataset)

    report = summary.report
    assert (report.character_count, report.work_count, report.trope_count) == (4, 2, 3)
    assert (report.raw_rows, report.duplicate_rows, report.mapping_count) == (10, 5, 5)
    assert summary.by_medium == (
        MediumSummary("animated", 8, 2, 1, 2, 3),
        MediumSummary("live", 1, 1, 1, 1, 1),
        MediumSummary("unknown", 1, 1, 1, 1, 1),
    )


def test_summary_for_header_only_source(tmp_path) -> None:
    source = tmp_path / "empty.csv"
    source.write_text(HEADER, encoding="utf-8")

    summary = summarize_dataset(load_csv(source))

    report = summary.report
    assert (report.character_count, report.work_count, report.trope_count) == (0, 0, 0)
    assert (report.raw_rows, report.duplicate_rows, report.mapping_count) == (0, 0, 0)
    assert summary.by_medium == (MediumSummary("unknown", 0, 0, 0, 0, 0),)
