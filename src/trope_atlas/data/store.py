import hmac
import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from secrets import token_bytes
from uuid import uuid4

from . import permissions
from .demo import DEMO_V2_HASHES, DEMO_V2_SOURCE, validate_demo_v2
from .identity import ID_VERSION, stable_id
from .loading import (
    DEFAULT_MAX_CSV_BYTES,
    PathLike,
    _csv_bytes,
    _csv_medium,
    _DatasetBuilder,
    _parse_csv,
)
from .local_confirmation import _registry_path
from .metadata import MetadataRepository, metadata_digests, reconcile_metadata
from .metadata_policy import METADATA_POLICY_VERSION
from .metadata_schema import METADATA_TABLES
from .model import Character, Dataset, Medium, SourceReport
from .paths import resolve_data_dir
from .permissions import (
    LOCAL_ANALYSIS,
    DataLoadError,
    Grant,
    _authorize,
    _registered_paths,
    file_state,
    require_current,
)
from .permissions import SCHEMA_VERSION as CSV_SCHEMA_VERSION
from .store_schema import MIGRATIONS, SCHEMA_VERSION
from .text import search_key

TRANSFORM_VERSION = f"csv-v1/id-v{ID_VERSION}"
NORMALIZER_VERSION = "nfkc-casefold-space-v1"

# These queries cover the state used to serve an active Dataset. History is
# retained separately and is never a fallback for the active view.
_ACTIVE_FILES = """
    SELECT a.source_id, f.relative_path, f.sha256, f.schema_version,
           i.source_revision, i.media, i.raw_rows, i.duplicate_rows, i.grant_json,
           f.source_file_id
    FROM active_snapshot a
    JOIN ingest_run r ON r.ingest_id = a.ingest_id AND r.status = 'success'
    JOIN ingest_file i ON i.ingest_id = r.ingest_id
    JOIN source_file f ON f.source_file_id = i.source_file_id AND f.source_id = a.source_id
    ORDER BY a.source_id, f.relative_path, f.source_file_id
"""
_SCHEMA_SQL = "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
_SEALED_QUERIES = (
    "SELECT * FROM active_snapshot ORDER BY source_id",
    "SELECT r.* FROM ingest_run r JOIN active_snapshot a USING (ingest_id) ORDER BY r.source_id",
    "SELECT s.* FROM source_record s JOIN active_snapshot a USING (source_id) ORDER BY source_id",
    _ACTIVE_FILES,
    """SELECT f.* FROM source_file f WHERE f.source_file_id IN (
        SELECT i.source_file_id FROM ingest_file i JOIN active_snapshot a USING(ingest_id)
    ) ORDER BY f.source_file_id""",
    "SELECT * FROM character ORDER BY character_id",
    "SELECT * FROM work ORDER BY work_id",
    "SELECT * FROM trope ORDER BY trope_id",
    "SELECT * FROM character_trope ORDER BY character_id, trope_id",
    "SELECT * FROM mapping_evidence ORDER BY character_id, trope_id, source_file_id",
)


def _json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _blocked() -> DataLoadError:
    return DataLoadError(
        "SOURCE_PERMISSION_BLOCKED: store integrity validation failed (seal, key or schema). "
        "See README for recovery using a separate data directory."
    )


def _digest(
    db: sqlite3.Connection, key: bytes, *, version: int = SCHEMA_VERSION
) -> str:
    digest = hmac.new(key, f"Trope Atlas store v{version}\n".encode(), "sha256")
    queries = _SEALED_QUERIES
    if version >= 2:
        queries += (
            _SCHEMA_SQL,
            "SELECT s.* FROM source_record s JOIN metadata_source USING(source_id) ORDER BY source_id",
            *(
                f"SELECT * FROM {table} ORDER BY 1,2{',3' if table == 'review_evidence' else ''}"
                for table in METADATA_TABLES
            ),
        )
    for query in queries:
        digest.update(b"\n")
        for row in db.execute(query):
            digest.update(_json(row).encode("utf-8") + b"\n")
    return digest.hexdigest()


class _MigrationRequired(Exception):
    pass


@dataclass(frozen=True)
class _ReadReceipt:
    state: tuple
    key: bytes
    source_states: tuple
    grants: tuple[Grant, ...]
    records: list[tuple]


class SQLiteStore:
    """Canonical local CSV store, separate from replaceable analysis caches."""

    def __init__(self, data_dir: PathLike | None = None) -> None:
        self.directory = resolve_data_dir(data_dir) / "store"
        self._confirmation_registry = _registry_path(self.directory.parent)
        self.path = self.directory / "trope_atlas.sqlite3"
        self._key_path = self.directory / ".store-key"
        self._receipt: _ReadReceipt | None = None
        self._snapshot: tuple[Dataset, str] | None = None

    def _store_state(self) -> tuple:
        # A reader can update -shm without changing the database or WAL.
        wal = self.path.with_suffix(".sqlite3-wal")
        journal = self.path.with_suffix(".sqlite3-journal")
        wal_state = self._file_header_state(wal, 32)
        # SQLite can create an empty WAL while opening the first reader.
        return (
            self._file_header_state(self.path, 100),
            file_state(self._key_path),
            wal_state if wal_state[1] else (None, b""),
            file_state(journal),
        )

    @staticmethod
    def _file_header_state(path: Path, size: int) -> tuple:
        try:
            with path.open("rb") as file:
                return file_state(path), file.read(size)
        except FileNotFoundError:
            return (None, b"")

    @staticmethod
    def _source_states(grants: tuple[Grant, ...]) -> tuple:
        return tuple(file_state(grant.path) for grant in grants)

    @contextmanager
    def _active_read(self, *, full: bool = False):
        try:
            with self._read_transaction() as (db, key, before):
                receipt = self._receipt
                if (
                    full
                    or receipt is None
                    or (receipt.state, receipt.key) != (before, key)
                    or receipt.source_states != self._source_states(receipt.grants)
                ):
                    self._receipt = None
                    self._snapshot = None
                    records, grants = self._validate_active(
                        db, key, check_sources=False
                    )
                    sources = self._source_states(grants)
                    if grants:
                        require_current(grants)
                    receipt = _ReadReceipt(before, key, sources, grants, records)
                elif receipt.grants:
                    require_current(receipt.grants, full=False)

                if (
                    before != self._store_state()
                    or receipt.source_states != self._source_states(receipt.grants)
                ):
                    raise DataLoadError(
                        "SOURCE_PERMISSION_BLOCKED: inputs changed during validation."
                    )
                self._receipt = receipt
                yield db, key, receipt.records, receipt.grants
                if (
                    before != self._store_state()
                    or receipt.source_states != self._source_states(receipt.grants)
                ):
                    raise DataLoadError(
                        "SOURCE_PERMISSION_BLOCKED: inputs changed during read."
                    )
        except (OSError, ValueError):
            self._receipt = None
            self._snapshot = None
            raise

    def verify(self) -> str:
        """Run an explicit full seal and source verification."""
        with self._active_read(full=True) as (db, _, records, grants):
            return self._fingerprint(db, records, grants)

    def _key(self, *, create: bool) -> bytes:
        if any(path.resolve() != path for path in (self.path, self._key_path)):
            raise _blocked()
        if create and not self.path.exists() and not self._key_path.exists():
            self.directory.mkdir(parents=True, exist_ok=True)
            try:
                with self._key_path.open("xb") as stream:
                    stream.write(token_bytes(32))
            except FileExistsError:
                pass
        try:
            with self._key_path.open("rb") as stream:
                key = stream.read(33)
        except FileNotFoundError:
            raise _blocked() from None
        if len(key) != 32:
            raise _blocked()
        return key

    @contextmanager
    def _transaction(
        self, *, write: bool = False, create: bool = True
    ) -> Iterator[tuple[sqlite3.Connection, bytes]]:
        key = self._key(create=write and create)
        mode = ("rwc" if create else "rw") if write else "ro"
        try:
            with closing(
                sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True)
            ) as db:
                db.execute("PRAGMA foreign_keys = ON")
                db.execute("PRAGMA trusted_schema = OFF")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                with db:
                    version = db.execute("PRAGMA user_version").fetchone()[0]
                    if (
                        write
                        and create
                        and version == 0
                        and not db.execute(
                            "SELECT 1 FROM sqlite_schema LIMIT 1"
                        ).fetchone()
                    ):
                        for statement in MIGRATIONS[1]:
                            db.execute(statement)
                        db.execute("PRAGMA user_version = 1")
                        self._seal(db, key, version=1)
                        version = 1
                    if version == 1 and write:
                        # Authenticate the original snapshot before signing any v2 state.
                        with closing(sqlite3.connect(":memory:")) as expected:
                            for statement in MIGRATIONS[1]:
                                expected.execute(statement)
                            if (
                                db.execute(_SCHEMA_SQL).fetchall()
                                != expected.execute(_SCHEMA_SQL).fetchall()
                            ):
                                raise _blocked()
                        self._validate_active(db, key, version=1)
                        for statement in MIGRATIONS[2]:
                            db.execute(statement)
                        db.execute("PRAGMA user_version = 2")
                        self._seal(db, key)
                        version = 2
                    if version == 1 and not write:
                        self._validate_active(db, key, version=1)
                        raise _MigrationRequired
                    if version != SCHEMA_VERSION:
                        raise DataLoadError(
                            "SOURCE_SCHEMA_UNSUPPORTED: use a supported Trope Atlas store."
                        )
                    yield db, key
        except sqlite3.Error as error:
            code = (
                "INVALID_FOREIGN_KEY"
                if getattr(error, "sqlite_errorname", "")
                == "SQLITE_CONSTRAINT_FOREIGNKEY"
                else "STORE_SQLITE_ERROR"
            )
            raise DataLoadError(f"{code}: SQLite operation failed.") from error

    @staticmethod
    def _seal(
        db: sqlite3.Connection, key: bytes, *, version: int = SCHEMA_VERSION
    ) -> None:
        db.execute(
            "INSERT OR REPLACE INTO store_seal VALUES (1, ?)",
            (_digest(db, key, version=version),),
        )

    def _validate_active(
        self,
        db: sqlite3.Connection,
        key: bytes,
        *,
        version: int = SCHEMA_VERSION,
        replacing: frozenset[str] = frozenset(),
        check_sources: bool = True,
    ) -> tuple[list[tuple], tuple[Grant, ...]]:
        seal = db.execute("SELECT digest FROM store_seal WHERE id = 1").fetchone()
        if not seal or not hmac.compare_digest(
            seal[0], _digest(db, key, version=version)
        ):
            raise _blocked()
        records = db.execute(_ACTIVE_FILES).fetchall()
        registry = tuple(_registered_paths(self._confirmation_registry))
        grants = []
        for source, name, digest, schema, revision, *_, manifest, _file_id in records:
            if source in replacing:
                continue
            for path in registry:
                if path.name != name:
                    continue
                try:
                    grant = _authorize(
                        path, LOCAL_ANALYSIS, registry=self._confirmation_registry
                    )
                except DataLoadError:
                    continue
                if (
                    grant.source_id == source
                    and digest in grant.hashes
                    and grant.schema_version == schema
                    and grant.revision == revision
                    and _json(grant.manifest()) == manifest
                ):
                    if check_sources and (
                        grant.confirmation_registry is not None
                        or source == DEMO_V2_SOURCE
                    ):
                        require_current((grant,))
                    grants.append(grant)
                    break
            else:
                raise DataLoadError(
                    "SOURCE_PERMISSION_BLOCKED: active source confirmation or approval changed."
                )
        if (
            len({row[0] for row in records})
            != db.execute("SELECT count(*) FROM active_snapshot").fetchone()[0]
        ):
            raise _blocked()
        return records, tuple(grants)

    @contextmanager
    def _read_transaction(self) -> Iterator[tuple[sqlite3.Connection, bytes, tuple]]:
        # Enter the transaction before yielding so a caller error cannot trigger a retry.
        with ExitStack() as stack:
            state = self._store_state()
            try:
                transaction = stack.enter_context(self._transaction())
            except _MigrationRequired:
                with self._transaction(write=True, create=False):
                    pass
                state = self._store_state()
                transaction = stack.enter_context(self._transaction())
            yield (*transaction, state)

    @property
    def metadata(self) -> MetadataRepository:
        return MetadataRepository(self)

    @contextmanager
    def _metadata_transaction(
        self, *, write: bool = False
    ) -> Iterator[sqlite3.Connection]:
        if not write:
            with self._active_read() as (db, _, records, _):
                if not records:
                    raise _blocked()
                yield db
            return
        self._receipt = None
        self._snapshot = None
        with self._transaction(write=True, create=False) as (db, key):
            records, _ = self._validate_active(db, key)
            if not records:
                raise _blocked()
            yield db
            self._seal(db, key)

    def load(self) -> Dataset:
        """Read active, currently authorized data in a single consistent transaction."""
        return self.load_snapshot()[0]

    def load_snapshot(self) -> tuple[Dataset, str]:
        """Load data and its fingerprint from the same validated read view."""
        with self._active_read() as (db, _, records, grants):
            fingerprint = self._fingerprint(db, records, grants)
            snapshot = self._snapshot
            if snapshot is not None and snapshot[1] == fingerprint:
                return snapshot
            builder = _DatasetBuilder()
            builder.sources.extend(
                SourceReport(row[1], row[5], row[6], row[7]) for row in records
            )
            for source, original_id, name, title, medium, trope in db.execute("""
                SELECT c.source_id, c.source_char_id, c.source_name, w.source_work_title,
                       c.medium, t.source_trope_name
                FROM character c JOIN work w USING(work_id)
                JOIN character_trope ct USING(character_id) JOIN trope t USING(trope_id)
                ORDER BY c.character_id, t.trope_id
            """):
                character_key = (source, original_id)
                if character_key not in builder.characters:
                    builder.characters[character_key] = Character(
                        original_id, name, title, medium, source_id=source
                    )
                    builder.character_to_tropes[character_key] = set()
                builder.character_to_tropes[character_key].add(trope)
            snapshot = builder.finish(grants, canonical=True), fingerprint
            require_current(grants, full=False)
            self._snapshot = snapshot
            return snapshot

    def ingest_csvs(
        self,
        paths: Iterable[PathLike],
        *,
        media: Iterable[Medium | None] | None = None,
        max_csv_bytes: int = DEFAULT_MAX_CSV_BYTES,
    ) -> tuple[str, ...]:
        """Atomically replace the snapshots represented by a batch of approved CSVs."""
        self._receipt = None
        self._snapshot = None
        files = tuple(map(Path, paths))
        selections = (None,) * len(files) if media is None else tuple(media)
        if not files or len(selections) != len(files):
            raise DataLoadError("Supply one medium per CSV in a nonempty batch.")
        grants = tuple(
            _authorize(path, LOCAL_ANALYSIS, registry=self._confirmation_registry)
            for path in files
        )
        grouped = defaultdict(list)
        for grant, medium in zip(grants, selections, strict=True):
            grouped[grant.source_id].append((grant, medium))
        started = _now()
        batches = {
            source: _Batch(group, started) for source, group in sorted(grouped.items())
        }
        # Establish the schema independently so a failed first ingest can still be recorded.
        with self._transaction(write=True) as (db, key):
            self._validate_active(db, key, replacing=frozenset(batches))
        try:
            for batch in batches.values():
                if any(grant.source_id == DEMO_V2_SOURCE for grant, _ in batch.inputs):
                    validate_demo_v2()
                batch.read(max_csv_bytes)
            with self._transaction(write=True) as (db, key):
                self._validate_active(db, key, replacing=frozenset(batches))
                db.execute("PRAGMA defer_foreign_keys = ON")
                for batch in batches.values():
                    require_current(tuple(grant for grant, _ in batch.inputs))
                    batch.write(db)
                reconcile_metadata(db)
                self._seal(db, key)
        except DataLoadError as error:
            if not str(error).startswith("SOURCE_PERMISSION_BLOCKED"):
                with self._transaction(write=True) as (db, key):
                    self._validate_active(db, key, replacing=frozenset(batches))
                    for batch in batches.values():
                        batch.record_failure(db, error)
            raise
        return tuple(batch.ingest_id for batch in batches.values())

    def fingerprint(self) -> str:
        with self._validated_fingerprint() as (fingerprint, _, _):
            return fingerprint

    @contextmanager
    def _validated_fingerprint(self) -> Iterator[tuple[str, bytes, tuple[str, ...]]]:
        with self._active_read() as (db, key, records, grants):
            statuses = tuple(sorted({grant.status for grant in grants}))
            yield self._fingerprint(db, records, grants), key, statuses

    @staticmethod
    def _fingerprint(
        db: sqlite3.Connection, records: list[tuple], grants: tuple[Grant, ...]
    ) -> str:
        if not records:
            raise _blocked()
        manifests = db.execute("""
            SELECT a.source_id, r.transform_version, r.input_manifest_sha256
            FROM active_snapshot a JOIN ingest_run r USING(ingest_id)
            ORDER BY a.source_id
        """).fetchall()
        metadata, metadata_rights = metadata_digests(db)
        if any(grant.source_id == DEMO_V2_SOURCE for grant in grants):
            metadata = sha256(
                _json(
                    [
                        metadata,
                        DEMO_V2_HASHES["metadata.json"],
                        DEMO_V2_HASHES["manifest.json"],
                    ]
                ).encode()
            ).hexdigest()
        rights = sha256(
            _json(
                [
                    metadata_rights,
                    [
                        [
                            grant.source_id,
                            grant.revision,
                            sorted(grant.hashes),
                            grant.manifest(),
                        ]
                        for grant in grants
                    ],
                ]
            ).encode()
        ).hexdigest()
        return sha256(
            _json(
                {
                    "active_source_manifest": manifests,
                    "schema_version": SCHEMA_VERSION,
                    "transform_version": TRANSFORM_VERSION,
                    "normalizer_version": NORMALIZER_VERSION,
                    "permission_policy_version": [
                        permissions.POLICY_VERSION,
                        METADATA_POLICY_VERSION,
                    ],
                    "rights_digest": rights,
                    "metadata_digest": metadata,
                }
            ).encode()
        ).hexdigest()


class _Batch:
    def __init__(self, inputs: list[tuple[Grant, Medium | None]], started: str) -> None:
        self.inputs = sorted(inputs, key=lambda item: item[0].path.name)
        self.source_id = self.inputs[0][0].source_id
        self.started = started
        self.ingest_id = str(uuid4())
        self.builder = _DatasetBuilder(track_evidence=True)
        self.files: list[tuple] = []
        self.manifest = []
        self.rejected_rows = 0

    def read(self, limit: int) -> None:
        names = [grant.path.name for grant, _ in self.inputs]
        if len(set(names)) != len(names):
            raise DataLoadError("SOURCE_SCHEMA_UNSUPPORTED: duplicate file locator.")
        for grant, selection in self.inputs:
            medium = _csv_medium(grant.path, selection)
            content, digest = _csv_bytes(grant, limit)
            self.manifest.append(
                {
                    **grant.manifest(),
                    "sha256": digest,
                    "media": medium,
                    "source_revision": grant.revision,
                }
            )
            try:
                _parse_csv(self.builder, grant, medium, content)
            except DataLoadError as error:
                code = str(error).partition(":")[0]
                self.rejected_rows = int(
                    code.startswith(("CSV_ROW_", "CSV_EMPTY_", "CHARACTER_ID_"))
                )
                raise
            self.files.append(
                (
                    stable_id("source_file", self.source_id, grant.path.name, digest),
                    self.source_id,
                    grant.path.name,
                    medium,
                    digest,
                    len(content),
                    grant.revision,
                    CSV_SCHEMA_VERSION,
                    None,
                )
            )

    def _source(self, db: sqlite3.Connection) -> None:
        grant = self.inputs[0][0]
        status = self._status()
        db.execute(
            """
            INSERT INTO source_record
                (source_id, name, source_kind, permission_status, permission_evidence_uri,
                 permission_scope_json, processing_policy, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                permission_scope_json = excluded.permission_scope_json
            WHERE source_record.source_id LIKE 'user:%'
        """,
            (
                self.source_id,
                self.source_id,
                "synthetic" if status == "synthetic" else "user_supplied",
                status,
                grant.evidence,
                _json([item.manifest() for item, _ in self.inputs]),
                "synthetic_only" if status == "synthetic" else "allow_local_confirmed",
                self.started,
            ),
        )

    def _run(
        self, db: sqlite3.Connection, status: str, error: DataLoadError | None = None
    ) -> None:
        duplicates = sum(report.duplicate_rows for report in self.builder.sources)
        message = str(error) if error else ""
        code, _, detail = message.partition(":")
        row = re.search(r":(\d+):", detail)
        if error and not re.fullmatch("[A-Z_]+", code):
            code = "INPUT_INVALID"
        report = {
            "error_code": code or None,
            "row": int(row[1]) if row else None,
            "inputs": self.manifest,
        }
        manifest_hash = sha256(
            _json([self.source_id, TRANSFORM_VERSION, self.manifest]).encode()
        ).hexdigest()
        db.execute(
            "INSERT INTO ingest_run VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                self.ingest_id,
                self.source_id,
                TRANSFORM_VERSION,
                manifest_hash,
                self.started,
                _now(),
                status,
                self.builder.rows_read,
                self.builder.rows_read - duplicates if status == "success" else 0,
                duplicates,
                self.rejected_rows,
                code or None,
                _json(report),
            ),
        )

    def record_failure(self, db: sqlite3.Connection, error: DataLoadError) -> None:
        self._source(db)
        self._run(db, "failed", error)

    def write(self, db: sqlite3.Connection) -> None:
        self._source(db)
        self._run(db, "success")
        # Replace relationships first. Keep first registration IDs for surviving entities.
        previous = {
            table: dict(
                db.execute(
                    f"SELECT {table}_id, created_ingest_id FROM {table} WHERE source_id = ?",
                    (self.source_id,),
                )
            )
            for table in ("character", "work", "trope")
        }
        for table in ("character", "trope", "work"):
            db.execute(f"DELETE FROM {table} WHERE source_id = ?", (self.source_id,))
        for file, manifest, report, (grant, _) in zip(
            self.files, self.manifest, self.builder.sources, self.inputs, strict=True
        ):
            db.execute(
                "INSERT INTO source_file VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(source_file_id) DO NOTHING",
                file,
            )
            db.execute(
                "INSERT INTO ingest_file VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self.ingest_id,
                    file[0],
                    manifest["media"],
                    report.raw_rows,
                    report.duplicate_rows,
                    _json(grant.manifest()),
                    grant.revision,
                ),
            )
        revision = self._revision()
        written_works = set()
        written_tropes = set()
        for key, character in self.builder.characters.items():
            work_id = character.work_key.work_id
            if work_id not in written_works:
                db.execute(
                    "INSERT INTO work VALUES (?, ?, ?, ?, ?, 'active', ?)",
                    (
                        work_id,
                        self.source_id,
                        character.work,
                        search_key(character.work),
                        character.medium,
                        previous["work"].get(work_id, self.ingest_id),
                    ),
                )
                written_works.add(work_id)
            char_id = character.internal_id
            db.execute(
                "INSERT INTO character VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)",
                (
                    char_id,
                    character.char_id,
                    self.source_id,
                    character.char_id,
                    revision,
                    character.char_name,
                    search_key(character.char_name),
                    work_id,
                    character.medium,
                    previous["character"].get(char_id, self.ingest_id),
                ),
            )
            for name in self.builder.character_to_tropes[key]:
                trope_id = stable_id("trope", self.source_id, name)
                if trope_id not in written_tropes:
                    db.execute(
                        "INSERT INTO trope VALUES (?, ?, ?, ?, ?, 'active', ?)",
                        (
                            trope_id,
                            self.source_id,
                            name,
                            search_key(name),
                            revision,
                            previous["trope"].get(trope_id, self.ingest_id),
                        ),
                    )
                    written_tropes.add(trope_id)
                db.execute(
                    "INSERT INTO character_trope VALUES (?, ?)", (char_id, trope_id)
                )
        db.executemany(
            "INSERT INTO mapping_evidence VALUES (?, ?, ?, ?)",
            (
                (
                    self.builder.characters[key].internal_id,
                    stable_id("trope", self.source_id, trope),
                    self.files[file_index][0],
                    row,
                )
                for (key, trope, file_index), row in self.builder.evidence.items()
            ),
        )
        db.execute(
            "INSERT OR REPLACE INTO active_snapshot VALUES (?, ?)",
            (self.source_id, self.ingest_id),
        )
        db.execute(
            """
            UPDATE source_record SET permission_scope_json = ?, permission_status = ?,
                permission_evidence_uri = ?, processing_policy = ?
            WHERE source_id = ?
        """,
            (
                _json([item.manifest() for item, _ in self.inputs]),
                self._status(),
                self.inputs[0][0].evidence,
                "synthetic_only"
                if self._status() == "synthetic"
                else "allow_local_confirmed",
                self.source_id,
            ),
        )

    def _status(self) -> str:
        statuses = {grant.status for grant, _ in self.inputs}
        return statuses.pop() if len(statuses) == 1 else "restricted"

    def _revision(self) -> str | None:
        revisions = {grant.revision for grant, _ in self.inputs}
        return revisions.pop() if len(revisions) == 1 else None
