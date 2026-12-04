"""Persistent local confirmations for user-authored CSV inputs."""

import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from . import permissions
from .paths import resolve_data_dir
from .permissions import LOCAL_ANALYSIS, DataLoadError, Grant

_SOURCE = re.compile(r"user:[a-z][a-z0-9-]{0,63}")
_HEX = re.compile(r"[a-f0-9]{64}")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS confirmation (
    path TEXT PRIMARY KEY, source TEXT UNIQUE NOT NULL,
    digest TEXT NOT NULL, confirmed_at TEXT NOT NULL, policy TEXT NOT NULL
)
"""


def _registry_path(data_dir=None) -> Path:
    return resolve_data_dir(data_dir) / "local-confirmations.sqlite3"


@contextmanager
def _registry(path: Path, *, write=False):
    if path.resolve() != path:
        raise DataLoadError("LOCAL_CONFIRMATION_INVALID: unsafe registry path.")
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    mode = "rwc" if write else "ro"
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            with db:
                if write:
                    db.execute(_SCHEMA)
                yield db
    except sqlite3.Error as error:
        raise DataLoadError(
            "LOCAL_CONFIRMATION_INVALID: registry operation failed."
        ) from error


def _lookup(registry: Path, path: Path) -> Grant | None:
    if not registry.exists():
        return None
    with _registry(registry) as db:
        row = db.execute(
            "SELECT source, digest, confirmed_at, policy FROM confirmation WHERE path=?",
            (str(path),),
        ).fetchone()
    if row is None:
        return None
    source, digest, confirmed_at, version = row
    if (
        version != permissions.POLICY_VERSION
        or not confirmed_at
        or not isinstance(source, str)
        or not _SOURCE.fullmatch(source)
        or not isinstance(digest, str)
        or not _HEX.fullmatch(digest)
        or not _eligible_path(path)
    ):
        return None
    return _grant(path, registry, source, digest, confirmed_at)


def _paths(registry: Path) -> set[Path]:
    if not registry.exists():
        return set()
    with _registry(registry) as db:
        return {Path(row[0]) for row in db.execute("SELECT path FROM confirmation")}


def _eligible_path(path: Path) -> bool:
    from .permissions import _REVIEWED_GRANTS, _SYNTHETIC_INPUTS

    return (
        path.is_absolute()
        and not path.drive.startswith(("//", "\\\\"))
        and path.suffix.lower() == ".csv"
        and not any(":" in part for part in path.parts[1:])
        and not any(
            "aloha" in part.casefold()
            or re.search(r"(^|[^a-z])gala([^a-z]|$)", part.casefold())
            for part in path.parts
        )
        and not path.name.lower().startswith("char_features_")
        and path not in _REVIEWED_GRANTS
        and path not in _SYNTHETIC_INPUTS
        and path.resolve() == path
    )


def _grant(path, registry, source, digest, confirmed_at):
    return Grant(
        path,
        source,
        frozenset({digest}),
        "unknown",
        "user local confirmation",
        tuple((op, "allowed") for op in LOCAL_ANALYSIS),
        revision=confirmed_at,
        condition="explicit local confirmation bound to a CSV digest",
        confirmation_registry=registry,
    )


def register_csv(path, source: str, *, confirmed: bool, data_dir=None) -> Grant:
    from .loading import DEFAULT_MAX_CSV_BYTES, _check_size, _DatasetBuilder, _parse_csv
    from .permissions import _known_digest

    if confirmed is not True:
        raise DataLoadError("SOURCE_PERMISSION_BLOCKED: confirm local CSV use first.")
    path = Path(path)
    if not _SOURCE.fullmatch(source) or not _eligible_path(path):
        raise DataLoadError(
            "SOURCE_PERMISSION_BLOCKED: enter an eligible absolute CSV path and user: namespace."
        )
    registry = _registry_path(data_dir)
    if not path.is_file():
        raise DataLoadError("SOURCE_FILE_UNREADABLE: select a regular local CSV file.")
    with _registry(registry, write=True) as db:
        db.execute("BEGIN IMMEDIATE")
        conflict = db.execute(
            "SELECT path, source FROM confirmation WHERE path=? OR source=?",
            (str(path), source),
        ).fetchone()
        if conflict is not None and conflict != (str(path), source):
            raise DataLoadError(
                "SOURCE_PERMISSION_BLOCKED: path or namespace already registered."
            )
        _check_size(path.name, path.stat().st_size, DEFAULT_MAX_CSV_BYTES)
        with path.open("rb") as stream:
            content = stream.read(DEFAULT_MAX_CSV_BYTES + 1)
        _check_size(path.name, len(content), DEFAULT_MAX_CSV_BYTES)
        digest = sha256(content).hexdigest()
        if _known_digest(digest):
            raise DataLoadError(
                "SOURCE_PERMISSION_BLOCKED: use the existing source policy."
            )
        confirmed_at = datetime.now(UTC).isoformat()
        grant = _grant(path, registry, source, digest, confirmed_at)
        builder = _DatasetBuilder()
        _parse_csv(builder, grant, "unknown", content)
        builder.finish((grant,))
        db.execute(
            "INSERT OR REPLACE INTO confirmation VALUES (?, ?, ?, ?, ?)",
            (str(path), source, digest, confirmed_at, permissions.POLICY_VERSION),
        )
    return grant


def revoke_csv(source: str, *, data_dir=None) -> None:
    if not _SOURCE.fullmatch(source):
        raise DataLoadError("SOURCE_PERMISSION_BLOCKED: enter a user: namespace.")
    registry = _registry_path(data_dir)
    if registry.exists():
        with _registry(registry, write=True) as db:
            db.execute(
                "UPDATE confirmation SET confirmed_at='' WHERE source=?", (source,)
            )
