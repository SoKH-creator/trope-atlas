import argparse
import json
from dataclasses import asdict

from trope_atlas.analysis.dashboard import summarize_dataset

from .store import SQLiteStore


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Manage the approved local Trope Atlas store."
    )
    parser.add_argument("--data-dir", help="Absolute local data directory")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser(
        "ingest", help="Replace active snapshots from approved CSVs"
    )
    ingest.add_argument("paths", nargs="+")
    ingest.add_argument("--media", nargs="+", choices=("animated", "live", "unknown"))
    commands.add_parser("summary", help="Read canonical counts from the active store")
    args = parser.parse_args()
    try:
        store = SQLiteStore(args.data_dir)
        if args.command == "ingest":
            result = {"ingest_ids": store.ingest_csvs(args.paths, media=args.media)}
        else:
            summary = summarize_dataset(store.load())
            result = {
                "characters": summary.report.character_count,
                "works": summary.work_count,
                "tropes": summary.trope_count,
                "mappings": summary.report.mapping_count,
                "by_medium": [asdict(row) for row in summary.by_medium],
            }
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
