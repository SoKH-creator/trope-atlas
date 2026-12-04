from dataclasses import dataclass

from .permissions import DataLoadError

METADATA_POLICY_VERSION = "1"
LOCAL_METADATA = ("read_local", "transform", "derive")


@dataclass(frozen=True, slots=True)
class MetadataGrant:
    source_id: str
    status: str
    evidence: str
    operations: tuple[str, ...]
    fields: tuple[str, ...]
    revision: str
    condition: str = "approved typed observations"

    def manifest(self) -> dict:
        return {
            "source_id": self.source_id,
            "status": self.status,
            "evidence": self.evidence,
            "operations": sorted(set(self.operations)),
            "fields": sorted(set(self.fields)),
            "revision": self.revision,
            "condition": self.condition,
            "policy_version": METADATA_POLICY_VERSION,
        }


# Application-owned grants for metadata payloads are independent of CSV grants.
# D1-7 has no grants for real sources.
_REVIEWED_METADATA_GRANTS: dict[str, MetadataGrant] = {}


def authorize_metadata(source_id: str, field: str, *operations: str) -> MetadataGrant:
    grant = _REVIEWED_METADATA_GRANTS.get(source_id)
    if (
        grant is None
        or grant.source_id != source_id
        or grant.status not in {"synthetic", "verified", "restricted"}
        or not grant.evidence.strip()
        or not grant.revision.strip()
        or grant.condition != "approved typed observations"
        or field not in grant.fields
        or not set(operations).issubset(grant.operations)
    ):
        raise DataLoadError(
            "SOURCE_PERMISSION_BLOCKED: use an approved metadata source."
        )
    return grant


def current_metadata_manifest(source_id: str) -> dict | None:
    grant = _REVIEWED_METADATA_GRANTS.get(source_id)
    return grant.manifest() if grant is not None else None
