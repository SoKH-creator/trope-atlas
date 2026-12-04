"""Disposable, authenticated JSON analysis results for a validated SQLite store."""

import hmac
import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import sha256

from trope_atlas.data import DataLoadError, SQLiteStore
from trope_atlas.data import store as store_versions

_MANIFEST = """CREATE TABLE cache_manifest (
    cache_key TEXT PRIMARY KEY, cache_kind TEXT NOT NULL,
    dataset_fingerprint TEXT NOT NULL, schema_version TEXT NOT NULL,
    transform_version TEXT NOT NULL, analysis_api_version TEXT NOT NULL,
    params_json TEXT NOT NULL, created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('complete', 'invalid', 'stale')),
    output_schema_version TEXT NOT NULL, source_permission_status TEXT NOT NULL,
    row_count INTEGER NOT NULL, content_sha256 TEXT
)"""
_RESULT = """CREATE TABLE cache_result (
    cache_key TEXT PRIMARY KEY REFERENCES cache_manifest(cache_key) ON DELETE CASCADE,
    payload_json TEXT NOT NULL, signature TEXT NOT NULL
)"""
_OWNER = "CREATE TABLE cache_owner (signature TEXT NOT NULL)"
_SCHEMA = (_MANIFEST, _RESULT, _OWNER)
_CACHE_ERRORS = (
    OSError,
    sqlite3.Error,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
)


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(value: object) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def analysis_key(
    fingerprint: str,
    kind: str,
    *,
    api: str,
    algorithm: str,
    output: str,
    params: dict,
    seed: int | None = None,
) -> str:
    return digest([fingerprint, kind, api, algorithm, output, seed, params])


def _signature(key: bytes, value: object) -> str:
    return hmac.digest(key, canonical_json(value).encode("utf-8"), "sha256").hex()


class SnapshotChanged(DataLoadError):
    pass


def require_snapshot(expected: str, current: str) -> None:
    if expected != current:
        raise SnapshotChanged(
            "STORE_SNAPSHOT_CHANGED: reload the active data before viewing results."
        )


class ResultCache:
    def __init__(self, store: SQLiteStore, *, enabled: bool = True) -> None:
        self.store = store
        self.enabled = enabled
        self.path = store.directory / "analysis-cache.sqlite3"

    @contextmanager
    def _connect(
        self, key: bytes, *, write: bool = False
    ) -> Iterator[sqlite3.Connection]:
        # Resolve to the configured store path and avoid linked files.
        if self.path.resolve() != self.path:
            raise ValueError("Cache path is a link.")
        created = False
        if write:
            try:
                with self.path.open("xb"):
                    created = True
            except FileExistsError:
                pass
        if self.path.stat().st_nlink != 1:
            raise ValueError("Cache file has multiple links.")
        mode = "rw" if write else "ro"
        with (
            closing(
                sqlite3.connect(
                    f"{self.path.as_uri()}?mode={mode}", uri=True, timeout=0.2
                )
            ) as db,
            db,
        ):
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            owner = _signature(key, ["Trope Atlas analysis cache", digest(_SCHEMA)])
            if created:
                for statement in _SCHEMA:
                    db.execute(statement)
                db.execute("INSERT INTO cache_owner VALUES (?)", (owner,))
            actual = {
                sql
                for (sql,) in db.execute(
                    "SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL"
                )
            }
            if actual != set(_SCHEMA) or db.execute(
                "SELECT signature FROM cache_owner"
            ).fetchall() != [(owner,)]:
                raise ValueError("Unrecognized analysis cache.")
            yield db

    def clear(self) -> None:
        """Clear only the authenticated app cache, even when the store is blocked."""
        if self.path.exists():
            with self._connect(self.store._key(create=False), write=True) as db:
                db.execute("PRAGMA secure_delete = ON")
                db.execute("DELETE FROM cache_result")
                db.execute("DELETE FROM cache_manifest")

    def _read[R](
        self, key: bytes, identity: tuple, decode: Callable[[dict], R]
    ) -> R | None:
        if self.enabled:
            try:
                with self._connect(key) as db:
                    row = db.execute(
                        "SELECT m.*, r.payload_json, r.signature FROM cache_manifest m "
                        "JOIN cache_result r USING(cache_key) WHERE m.cache_key=?",
                        (identity[0],),
                    ).fetchone()
                    if row is not None:
                        *manifest, payload, signature = row
                        if (
                            tuple(manifest[:7]) == identity[:7]
                            and tuple(manifest[8:11]) == identity[7:10]
                            and hmac.compare_digest(
                                manifest[-1], sha256(payload.encode()).hexdigest()
                            )
                            and hmac.compare_digest(
                                signature, _signature(key, row[:-1])
                            )
                        ):
                            return decode(json.loads(payload))
            except _CACHE_ERRORS:
                pass
        return None

    def _write(self, key: bytes, identity: tuple, payload: dict, count: int) -> None:
        if self.enabled:
            try:
                encoded = canonical_json(payload)
                manifest = (
                    *identity[:7],
                    datetime.now(UTC).isoformat(),
                    *identity[7:10],
                    count,
                    sha256(encoded.encode()).hexdigest(),
                )
                signature = _signature(key, (*manifest, encoded))
                with self._connect(key, write=True) as db:
                    db.execute(
                        "INSERT OR REPLACE INTO cache_manifest VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        manifest,
                    )
                    db.execute(
                        "INSERT INTO cache_result VALUES (?,?,?)",
                        (identity[0], encoded, signature),
                    )
            except _CACHE_ERRORS:
                pass

    def resolve[R](
        self,
        *,
        fingerprint: str,
        kind: str,
        api: str,
        algorithm: str,
        output: str,
        params: dict,
        compute: Callable[[], R],
        encode: Callable[[R], tuple[dict, int]],
        decode: Callable[[dict], R],
        seed: int | None = None,
    ) -> R:
        cache_key = analysis_key(
            fingerprint,
            kind,
            api=api,
            algorithm=algorithm,
            output=output,
            params=params,
            seed=seed,
        )
        params_json = canonical_json(
            {"algorithm": algorithm, "seed": seed, "parameters": params}
        )
        with self.store._validated_fingerprint() as (current, key, statuses):
            require_snapshot(fingerprint, current)
            identity = (
                cache_key,
                kind,
                fingerprint,
                str(store_versions.SCHEMA_VERSION),
                store_versions.TRANSFORM_VERSION,
                api,
                params_json,
                "complete",
                output,
                canonical_json(statuses),
            )
            cached = self._read(key, identity, decode)
        result = compute() if cached is None else cached
        # Reopen the read view after computation or lookup to detect intervening
        # commits and policy changes. Publish only under the validated view.
        with self.store._validated_fingerprint() as (current, key, _):
            require_snapshot(fingerprint, current)
            if cached is None and self.enabled:
                payload, count = encode(result)
                self._write(key, identity, payload, count)
        return result
