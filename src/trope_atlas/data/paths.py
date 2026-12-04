import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def resolve_data_dir(explicit: str | Path | None = None) -> Path:
    """Resolve a local data directory without probing its contents."""
    configured = (
        explicit if explicit is not None else os.environ.get("TROPE_ATLAS_DATA_DIR")
    )
    if configured is None:
        return REPO_ROOT / "data"
    raw = os.fspath(configured)
    if "://" in raw or raw.startswith(("//", "\\\\")):
        raise ValueError("Use an absolute local data directory.")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise ValueError("Use an absolute local data directory.")
    return path
