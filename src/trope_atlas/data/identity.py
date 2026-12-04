import json
from uuid import UUID, uuid5

ID_VERSION = 1
ID_NAMESPACE = UUID("a4a00ada-d68f-5c45-8fcc-5f3c2b7b1134")
LEGACY_SOURCE_ID = "synthetic:legacy"


def stable_id(entity_kind: str, source_id: str, *raw_key_parts: str) -> str:
    """Build a v1 ID from original keys and a revision-independent source ID."""
    name = json.dumps(
        [entity_kind, source_id, *raw_key_parts],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return str(uuid5(ID_NAMESPACE, name))
