import argparse
import json
import sqlite3
from dataclasses import asdict

from trope_atlas.analysis.cache import ResultCache
from trope_atlas.analysis.store_results import StoreAnalysis

from .demo import DEMO_FILES, DEMO_MEDIA, DEMO_V2_FILES
from .local_confirmation import register_csv, revoke_csv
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
    commands.add_parser("verify", help="Run a full integrity and source check")
    commands.add_parser("summary", help="Read canonical counts from the active store")
    commands.add_parser(
        "clear-cache", help="Clear authenticated app-owned analysis entries"
    )
    register = commands.add_parser("register", help="Confirm local use of a user CSV")
    register.add_argument("path")
    register.add_argument("--source", required=True, help="Stable user:slug namespace")
    register.add_argument("--confirm-local-use", action="store_true")
    revoke = commands.add_parser("revoke", help="Withdraw a local confirmation")
    revoke.add_argument("source")
    demo = commands.add_parser(
        "ingest-demo", help="Import the packaged fictional demo (default: v1)"
    )
    demo.add_argument(
        "--demo-version",
        choices=("1", "2"),
        default="1",
        help="Choose v1 (CLI default) or v2 (GUI default)",
    )
    args = parser.parse_args()
    try:
        store = SQLiteStore(args.data_dir)
        if args.command == "ingest":
            result = {"ingest_ids": store.ingest_csvs(args.paths, media=args.media)}
        elif args.command == "ingest-demo":
            files = DEMO_V2_FILES if args.demo_version == "2" else DEMO_FILES
            result = {"ingest_ids": store.ingest_csvs(files, media=DEMO_MEDIA)}
        elif args.command == "register":
            result = register_csv(
                args.path,
                args.source,
                confirmed=args.confirm_local_use,
                data_dir=args.data_dir,
            ).manifest()
        elif args.command == "revoke":
            revoke_csv(args.source, data_dir=args.data_dir)
            result = {"confirmation_revoked": args.source}
        elif args.command == "verify":
            result = {"fingerprint": store.verify()}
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
