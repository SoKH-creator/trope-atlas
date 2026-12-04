import argparse
import json
import sqlite3
from dataclasses import asdict

from trope_atlas.analysis.cache import ResultCache
from trope_atlas.analysis.store_results import StoreAnalysis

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
    commands.add_parser(
        "clear-cache", help="Clear authenticated app-owned analysis entries"
    )
    args = parser.parse_args()
    try:
        store = SQLiteStore(args.data_dir)
        if args.command == "ingest":
            result = {"ingest_ids": store.ingest_csvs(args.paths, media=args.media)}
        elif args.command == "clear-cache":
            ResultCache(store).clear()
            result = {"cache_cleared": True}
        else:
            summary = StoreAnalysis.load(store).summary()
            result = {
                "characters": summary.report.character_count,
                "works": summary.work_count,
                "tropes": summary.trope_count,
                "mappings": summary.report.mapping_count,
                "by_medium": [asdict(row) for row in summary.by_medium],
            }
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
