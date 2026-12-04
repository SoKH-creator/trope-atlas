from hashlib import sha256
from pathlib import Path

import pytest

from trope_atlas.data import loading, permissions
from trope_atlas.data.identity import LEGACY_SOURCE_ID


def register_synthetic(monkeypatch, path, *, source_id=LEGACY_SOURCE_ID):
    """Register bytes authored by the calling test, including malformed fixtures."""
    path = Path(path).absolute()
    digest = sha256(path.read_bytes()).hexdigest()
    monkeypatch.setitem(
        permissions._SYNTHETIC_INPUTS, path, (source_id, frozenset({digest}))
    )


def load_csv(path, **kwargs):
    with pytest.MonkeyPatch.context() as patch:
        register_synthetic(patch, path)
        return loading.load_csv(path, **kwargs)


def load_csvs(paths, **kwargs):
    paths = tuple(paths)
    with pytest.MonkeyPatch.context() as patch:
        for path in paths:
            register_synthetic(patch, path)
        return loading.load_csvs(paths, **kwargs)


def load_aloha_zip(path, **kwargs):
    with pytest.MonkeyPatch.context() as patch:
        register_synthetic(patch, path)
        return loading.load_aloha_zip(path, **kwargs)
