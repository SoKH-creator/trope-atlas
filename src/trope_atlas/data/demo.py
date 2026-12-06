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


def fictional_metadata(source: str = DEMO_SOURCE) -> dict:
    """Return the reviewed fictional assertions with their original natural keys."""
    from .permissions import DataLoadError

    if source == DEMO_V2_SOURCE:
        return validate_demo_v2()
    if source != DEMO_SOURCE:
        return {}
    with (DEMO_DIR / "metadata.json").open("rb") as stream:
        content = stream.read(1024**2)
    if sha256(content).hexdigest() != _METADATA_SHA256:
        raise DataLoadError(
            "SOURCE_FILE_HASH_MISMATCH: restore the bundled fictional metadata."
        )
    return json.loads(content)


DEMO_V2_SOURCE = "synthetic:trope-atlas-demo-v2"
DEMO_V2_DIR = DEMO_DIR.with_name("demo_seed_v2")
DEMO_V2_FILES = tuple(DEMO_V2_DIR / f"{medium}.csv" for medium in DEMO_MEDIA)
DEMO_V2_EVIDENCE = "demo_seed_v2/manifest.json"
DEMO_V2_HASHES = {
    "animated.csv": "54377793098de9b37ea22e866001abfa462f205cb365f047428a0d5d655bc8ab",
    "live.csv": "ecfac097050428c8e8944292c98fe19a034eff5c3c04ade21d56c71109780505",
    "metadata.json": "38d21957b8b7af3b0398af80f3e4c19ec22d590a2a85241f3728d4631e69ac62",
    "manifest.json": "047d53a3004c73d0023209fc3860bf0eba5698d85939bc52d9d80bb24d57e196",
}
DEMO_SOURCES = (DEMO_SOURCE, DEMO_V2_SOURCE)
DEMO_V2_NAME = "Trope Atlas 가상 캐릭터 시연"
DEMO_V2_CREDIT = f"{DEMO_V2_SOURCE} · 버전 2 · seed 120052 · 가상 데이터 · CC0-1.0 적용 확인 중"


def _v2_bytes(filename: str) -> bytes:
    from .permissions import DataLoadError

    path = DEMO_V2_DIR / filename
    try:
        if path.resolve() != path:
            raise OSError("Unexpected bundled file path")
        with path.open("rb") as stream:
            content = stream.read(1024**2 + 1)
    except OSError as error:
        raise DataLoadError(f"SOURCE_FILE_UNREADABLE: {filename}") from error
    if (
        len(content) > 1024**2
        or sha256(content).hexdigest() != DEMO_V2_HASHES[filename]
    ):
        raise DataLoadError(f"SOURCE_FILE_HASH_MISMATCH: {filename}")
    return content


def validate_demo_v2() -> dict:
    """Verify the bundled v2 manifest and return checked fictional metadata."""
    from .permissions import DataLoadError

    manifest = json.loads(_v2_bytes("manifest.json"))
    expected = {
        name: digest
        for name, digest in DEMO_V2_HASHES.items()
        if name != "manifest.json"
    }
    if (
        manifest["source"] != DEMO_V2_SOURCE
        or manifest["version"] != 2
        or manifest["seed"] != 120052
        or manifest["status"] != "synthetic"
        or manifest["license"] != "CC0-1.0"
        or manifest["sha256"] != expected
    ):
        raise DataLoadError("SOURCE_FILE_HASH_MISMATCH: v2 manifest declarations.")
    return json.loads(_v2_bytes("metadata.json"))
