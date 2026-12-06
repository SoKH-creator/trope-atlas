from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .demo import (
    DEMO_EVIDENCE,
    DEMO_FILES,
    DEMO_HASHES,
    DEMO_SOURCE,
    DEMO_V2_EVIDENCE,
    DEMO_V2_FILES,
    DEMO_V2_HASHES,
    DEMO_V2_SOURCE,
    validate_demo_v2,
)
from .identity import LEGACY_SOURCE_ID
from .paths import REPO_ROOT

SCHEMA_VERSION = "1"
POLICY_VERSION = "2"
LOCAL_ANALYSIS = ("read_local", "transform", "derive")
CSV_FIELDS = ("feature", "char_id", "work", "char_name")


class DataLoadError(ValueError):
    """An input could not be read or failed validation."""


# First-party authored fixtures documented in examples/README.md. Git
# checkouts may use either of the listed byte sequences (LF or CRLF).
_EXAMPLES = REPO_ROOT / "examples"
_SYNTHETIC_INPUTS = {
    _EXAMPLES / "characters.csv": (
        LEGACY_SOURCE_ID,
        frozenset(
            {
                "1866daa7f3526c3625318304912af31c04cb36e27bde82a48f74e501b5aba804",
                "b43016276ebf69b85d50acbf2acbc9524b387ec64d2d71660628c931489ed5af",
            }
        ),
    ),
    _EXAMPLES / "demo_animated.csv": (
        "synthetic:media-demo",
        frozenset(
            {
                "a3ca266e46ce9325ab2fe40bdd5a43564104b16dfc0ab1cc0c1ddebdbc7a5176",
                "d817fff0f741937d5542cb4d9bb82018193131692e2f4c9ab66b476ceead8ec4",
            }
        ),
    ),
    _EXAMPLES / "demo_live.csv": (
        "synthetic:media-demo",
        frozenset(
            {
                "8e7f78fd3ad6096c690ca1019d7127b9d4e7669a3dc22f142bc872c2fb7437ee",
                "75bedbeb4d3dafc17fad2418f89d3ffac3382a19b96ad34ab57795b50548ca55",
            }
        ),
    ),
}

_SYNTHETIC_INPUTS.update(
    {
        path: (DEMO_SOURCE, frozenset({digest}))
        for path, digest in zip(DEMO_FILES, DEMO_HASHES, strict=True)
    }
)

_SYNTHETIC_INPUTS.update(
    {
        path: (DEMO_V2_SOURCE, frozenset({DEMO_V2_HASHES[path.name]}))
        for path in DEMO_V2_FILES
    }
)
_DEMO_EVIDENCE = {DEMO_SOURCE: DEMO_EVIDENCE, DEMO_V2_SOURCE: DEMO_V2_EVIDENCE}


@dataclass(frozen=True, slots=True)
class Grant:
    path: Path
    source_id: str
    hashes: frozenset[str]
    status: str
    evidence: str
    operations: tuple[tuple[str, str], ...]
    schema_version: str = SCHEMA_VERSION
    revision: str | None = None
    fields: tuple[str, ...] = CSV_FIELDS
    condition: str = "approved file digest"

    confirmation_registry: Path | None = None

    def manifest(self) -> dict:
        manifest = {
            "status": self.status,
            "evidence": self.evidence,
            "file": self.path.name,
            "schema_version": self.schema_version,
            "scope": dict(self.operations),
            "fields": sorted(self.fields),
            "conditions": self.condition,
            # Existing approvals keep their original sealed declaration.
            "policy_version": "1",
        }

        if self.confirmation_registry is not None:
            from hashlib import sha256

            manifest["policy_version"] = POLICY_VERSION
            manifest["confirmation"] = {
                "confirmed_at": self.revision,
                "source": self.source_id,
                "sha256": next(iter(self.hashes)),
                "path_sha256": sha256(str(self.path).encode()).hexdigest(),
            }
        return manifest


# Reviewed grants remain authoritative over local confirmations.
_REVIEWED_GRANTS: dict[Path, Grant] = {}


def _known_digest(digest: str) -> bool:
    return (
        digest in DEMO_V2_HASHES.values()
        or any(digest in grant.hashes for grant in _REVIEWED_GRANTS.values())
        or any(digest in hashes for _, hashes in _SYNTHETIC_INPUTS.values())
    )


def _authorize(
    path: Path, operations: tuple[str, ...], *, registry: Path | None = None
) -> Grant:
    from .local_confirmation import _lookup, _registry_path

    path = path.absolute()
    grant = _REVIEWED_GRANTS.get(path)
    if grant is None and (fixture := _SYNTHETIC_INPUTS.get(path)) is not None:
        source, hashes = fixture
        ops = tuple((op, "allowed") for op in LOCAL_ANALYSIS)
        ops += tuple(
            (op, "unknown") for op in ("translate", "redistribute", "commercial")
        )
        evidence = _DEMO_EVIDENCE.get(source, "examples/README.md")
        grant = Grant(path, source, hashes, "synthetic", evidence, ops)
    if grant is None and path.suffix.lower() == ".csv":
        user = _lookup(registry or _registry_path(), path)
        if (
            user is not None
            and not _known_digest(next(iter(user.hashes)))
            and set(operations).issubset(LOCAL_ANALYSIS)
        ):
            return user
    if (
        grant is None
        or grant.path != path
        or grant.status not in {"synthetic", "verified", "restricted"}
        or not grant.evidence
        or not grant.hashes
        or grant.condition != "approved file digest"
        or not set(CSV_FIELDS).issubset(grant.fields)
        or any(dict(grant.operations).get(op) != "allowed" for op in operations)
        or path.resolve() != path
    ):
        raise DataLoadError("SOURCE_PERMISSION_BLOCKED: use an approved source.")
    if grant.schema_version != SCHEMA_VERSION:
        raise DataLoadError("SOURCE_SCHEMA_UNSUPPORTED: restore a supported input.")
    return grant


def _registered_paths(registry: Path) -> set[Path]:
    from .local_confirmation import _paths

    return _REVIEWED_GRANTS.keys() | _SYNTHETIC_INPUTS.keys() | _paths(registry)


def file_state(path: Path) -> tuple[int, ...] | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


@lru_cache(maxsize=64)
def _verify_csv_state(grant: Grant, state: tuple[int, ...] | None) -> None:
    from .loading import DEFAULT_MAX_CSV_BYTES, _csv_bytes

    _csv_bytes(grant, DEFAULT_MAX_CSV_BYTES)
    if state != file_state(grant.path):
        raise DataLoadError(
            "SOURCE_PERMISSION_BLOCKED: source changed during validation."
        )


def require_current(grants: tuple[Grant, ...], *, full: bool = True) -> None:
    from .loading import DEFAULT_MAX_CSV_BYTES, _csv_bytes

    if not grants:
        raise DataLoadError("SOURCE_PERMISSION_BLOCKED: reload a permitted source.")
    if any(grant.source_id == DEMO_V2_SOURCE for grant in grants):
        validate_demo_v2()
    for grant in grants:
        if (
            _authorize(grant.path, LOCAL_ANALYSIS, registry=grant.confirmation_registry)
            != grant
        ):
            raise DataLoadError("SOURCE_PERMISSION_BLOCKED: reload a permitted source.")
        if grant.confirmation_registry is not None or grant.source_id in (
            DEMO_SOURCE,
            DEMO_V2_SOURCE,
        ):
            if full:
                _csv_bytes(grant, DEFAULT_MAX_CSV_BYTES)
            else:
                _verify_csv_state(grant, file_state(grant.path))
