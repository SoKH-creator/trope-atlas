import json
import os
import subprocess
import sys
from hashlib import sha256

import pytest

from trope_atlas.analysis.store_results import StoreAnalysis
from trope_atlas.data import DataLoadError, SQLiteStore, load_csv, permissions
from trope_atlas.data.local_confirmation import register_csv, revoke_csv

CSV = "feature,char_id,work,char_name\nSignal,1,Paper Quay,Iru\n"


def test_local_confirmation_lifecycle(tmp_path, monkeypatch):
    path = tmp_path / "my.csv"
    data = tmp_path / "data"
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(data))
    with pytest.raises(DataLoadError, match="confirm local"):
        register_csv(path, "user:mine", confirmed=False)
    path.write_bytes(CSV.encode())
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        load_csv(path)
    with pytest.raises(DataLoadError, match="namespace"):
        register_csv(path, "synthetic:mine", confirmed=True)
    grant = register_csv(path, "user:mine", confirmed=True)
    assert (
        grant.manifest()["confirmation"]["sha256"]
        == sha256(path.read_bytes()).hexdigest()
    )
    assert grant.status == "unknown"
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        permissions._authorize(path, ("redistribute",))
    dataset = load_csv(path)
    store = SQLiteStore(data)
    store.ingest_csvs([path])
    analysis = StoreAnalysis.load(store)
    expected = analysis.summary()
    env = {**os.environ, "PYTHONUTF8": "1"}
    result = subprocess.check_output(
        [sys.executable, "-m", "trope_atlas.data", "--data-dir", str(data), "summary"],
        env=env,
        text=True,
        encoding="utf-8",
    )
    assert json.loads(result)["characters"] == expected.report.character_count == 1
    before = store.fingerprint()
    with monkeypatch.context() as patch:
        patch.setattr(permissions, "POLICY_VERSION", "next")
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            store.fingerprint()
    path.write_bytes(CSV.replace("Signal", "Counter Signal").encode())
    with pytest.raises(DataLoadError, match="HASH_MISMATCH"):
        analysis.validate()
    grant = register_csv(path, "user:mine", confirmed=True)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.fingerprint()
    store.ingest_csvs([path])
    assert store.fingerprint() != before
    revoke_csv(grant.source_id)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        dataset.require_current_permission()
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        store.fingerprint()
    assert path.exists() and store.path.exists()


def test_known_policy_cannot_be_overridden(tmp_path, monkeypatch):
    path = tmp_path / "restricted.csv"
    copy = tmp_path / "copy.csv"
    copy.write_bytes(CSV.encode())
    grant = permissions.Grant(
        path,
        "reviewed:fixture",
        frozenset({sha256(copy.read_bytes()).hexdigest()}),
        "prohibited",
        "fixture restriction",
        (),
    )
    monkeypatch.setitem(permissions._REVIEWED_GRANTS, path, grant)
    for candidate in (path, copy, tmp_path / "ALoHA" / "renamed.csv"):
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            register_csv(
                candidate, "user:mine", confirmed=True, data_dir=tmp_path / "data"
            )


def test_app_register_and_revoke(tmp_path, monkeypatch):
    from pathlib import Path

    from app_actions import click_text, nav
    from streamlit.testing.v1 import AppTest

    path = tmp_path / "own.csv"
    path.write_bytes(CSV.encode())
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(tmp_path / "app-data"))
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path)).run()
    app.radio[0].set_value("로컬 SQLite").run()
    app.text_input[0].set_value(str(path))
    app.text_input[1].set_value("user:own")
    next(item for item in app.checkbox if "읽고 변환" in item.label).check()
    click_text(app, "등록 및 가져오기")
    assert not app.exception and not app.error
    assert any(metric.value == "1" for metric in app.metric)
    nav(app, "데이터 관리")
    app.text_input[1].set_value("user:own")
    click_text(app, "출처 확인 철회")
    assert not app.exception
    assert not app.metric
    assert "SOURCE_PERMISSION_BLOCKED" in app.error[0].value


def test_aloha_requires_source_specific_confirmation(tmp_path, monkeypatch):
    folder = tmp_path / "ALOHA"
    folder.mkdir()
    animated = folder / "char_features_animated.csv"
    live = folder / "char_features_live.csv"
    animated.write_text(CSV, encoding="utf-8")
    live.write_text(CSV.replace(",1,", ",2,"), encoding="utf-8")
    data = tmp_path / "data"
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(data))

    for path, namespace in (
        (animated, "user:mine"),
        (live, "user:aloha-animated"),
        (folder / "renamed.csv", "user:aloha-live"),
        (tmp_path / "generic.csv", "user:aloha-live"),
    ):
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            register_csv(path, namespace, confirmed=True)
    with pytest.raises(DataLoadError, match="confirm local"):
        register_csv(animated, "user:aloha-animated", confirmed=False)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        load_csv(animated)

    animation_grant = register_csv(animated, "user:aloha-animated", confirmed=True)
    live_grant = register_csv(live, "user:aloha-live", confirmed=True)
    assert animation_grant.source_id == live_grant.source_id == "user:aloha"
    assert animation_grant.status == live_grant.status == "unknown"
    assert "ALOHA" in animation_grant.evidence
    for operation in ("translate", "redistribute", "commercial"):
        with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
            permissions._authorize(animated, (operation,))

    store = SQLiteStore(data)
    store.ingest_csvs([animated, live])
    analysis = StoreAnalysis.load(store)
    assert analysis.summary().report.character_count == 2
    assert analysis.summary().trope_count == 1

    live.write_text(CSV.replace(",1,", ",3,"), encoding="utf-8")
    with pytest.raises(DataLoadError, match="HASH_MISMATCH"):
        analysis.summary()
    register_csv(live, "user:aloha-live", confirmed=True)
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        analysis.summary()
    store.ingest_csvs([animated, live])
    analysis = StoreAnalysis.load(store)
    peer = StoreAnalysis.load(SQLiteStore(data))
    assert analysis.summary().report.character_count == 2
    assert peer.summary() == analysis.summary()
    revoke_csv("user:aloha-animated")
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        analysis.summary()
    with pytest.raises(DataLoadError, match="SOURCE_PERMISSION_BLOCKED"):
        peer.summary()
    assert load_csv(live).report.character_count == 1
