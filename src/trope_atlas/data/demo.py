"""Packaged fictional data and its immutable source policy."""

import json
from hashlib import sha256
from pathlib import Path

DEMO_SOURCE = "synthetic:saltglass-v1"
DEMO_DIR = Path(__file__).resolve().parent / "demo_seed"
DEMO_MEDIA = ("animated", "live")
DEMO_FILES = tuple(DEMO_DIR / f"{medium}.csv" for medium in DEMO_MEDIA)
DEMO_HASHES = (
    "c18d9d6b6300e52741ab7f633398fa762fb2f3d8cf12ea25e9312f5e94dab6dd",
    "2a7eefa421633eb202d50c1eb4a3f710227269b5958a7b4fe9689ed788270909",
)
DEMO_EVIDENCE = "demo_seed/manifest.json"
_METADATA_SHA256 = "bdfb17a65f1786502fbe12bcc5b5097ef06c6d2fe65cb096dea368d5b11756c7"


def fictional_metadata() -> dict:
    """Return the reviewed fictional assertions with their original natural keys."""
    from .permissions import DataLoadError

    with (DEMO_DIR / "metadata.json").open("rb") as stream:
        content = stream.read(1024**2)
    if sha256(content).hexdigest() != _METADATA_SHA256:
        raise DataLoadError(
            "SOURCE_FILE_HASH_MISMATCH: restore the bundled fictional metadata."
        )
    return json.loads(content)
