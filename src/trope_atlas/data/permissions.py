from dataclasses import dataclass
from pathlib import Path

from .identity import LEGACY_SOURCE_ID
from .paths import REPO_ROOT

SCHEMA_VERSION = "1"
POLICY_VERSION = "1"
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

    def manifest(self) -> dict:
        return {
            "status": self.status,
            "evidence": self.evidence,
            "file": self.path.name,
            "schema_version": self.schema_version,
            "scope": dict(self.operations),
            "fields": sorted(self.fields),
            "conditions": self.condition,
            "policy_version": POLICY_VERSION,
        }


# Only application-owned, reviewed policy can authorize a file.
_REVIEWED_GRANTS: dict[Path, Grant] = {}


def _authorize(path: Path, operations: tuple[str, ...]) -> Grant:
    path = path.absolute()
    grant = _REVIEWED_GRANTS.get(path)
    if grant is None and (fixture := _SYNTHETIC_INPUTS.get(path)) is not None:
        source, hashes = fixture
        ops = tuple((op, "allowed") for op in LOCAL_ANALYSIS)
        ops += tuple(
            (op, "unknown") for op in ("translate", "redistribute", "commercial")
        )
        grant = Grant(path, source, hashes, "synthetic", "examples/README.md", ops)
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


def _registered_paths() -> set[Path]:
    return _REVIEWED_GRANTS.keys() | _SYNTHETIC_INPUTS.keys()


def require_current(grants: tuple[Grant, ...]) -> None:
    if not grants or any(
        _authorize(grant.path, LOCAL_ANALYSIS) != grant for grant in grants
    ):
        raise DataLoadError("SOURCE_PERMISSION_BLOCKED: reload an approved source.")
