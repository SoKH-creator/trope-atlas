"""Opt-in smoke test against the actual Windows distribution ZIP."""

import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

import pytest
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from websockets.sync.client import connect

ARCHIVE = os.environ.get("TROPE_ATLAS_TEST_WINDOWS_ZIP")
pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or not ARCHIVE,
    reason="Set TROPE_ATLAS_TEST_WINDOWS_ZIP to test the built Windows archive",
)
TESTS = Path(__file__).resolve().parent
LAUNCH = """
import msvcrt
import os
import runpy
import sys
from pathlib import Path

stop = Path(sys.argv[1])
msvcrt.kbhit = stop.exists
msvcrt.getwch = lambda: '\\r'
def capture_url(url):
    if os.environ.get("TROPE_ATLAS_TEST_BROWSER_FAILURE"):
        raise OSError("browser unavailable")
    temporary = stop.with_suffix('.tmp')
    temporary.write_text(url, encoding='utf-8')
    temporary.replace(stop.with_suffix('.url'))

os.startfile = capture_url
runpy.run_path('launch.py', run_name='__main__')
"""
FEATURES = """
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["USERPROFILE"] = str(Path("data").resolve())
os.environ["NUMBA_CACHE_DIR"] = str(Path("data/numba-cache").resolve())
sys.path[:0] = [str(Path('src').resolve()), sys.argv[1]]
import test_submission_scope as scope
from app_actions import load, nav
from streamlit.testing.v1 import AppTest
from trope_atlas.ui.character_map import MAP

scope.APP = Path('app.py').resolve()
scope.test_submission_paths_and_manual_expansion_transfer(
    Path('data').resolve(), SimpleNamespace(setenv=os.environ.__setitem__)
)
app = AppTest.from_file(scope.APP, default_timeout=180).run()
load(app)
nav(app, MAP)
app.button(key='d5_fit_map').click().run()
assert not app.exception and not app.error
assert app.get('plotly_chart')
scope.check_hidden(app)
for source in ("소금유리 연대기 시연", "합성 예제", "매체 비교 합성 예제"):
    example = AppTest.from_file(scope.APP, default_timeout=30).run()
    example.radio(key="dg_source").set_value(source).run()
    load(example)
    assert not example.error
    assert example.session_state["d1_synthetic_dataset"].characters
"""


@pytest.fixture
def package(tmp_path, monkeypatch):
    windows = Path(os.environ["SystemRoot"])
    monkeypatch.setenv(
        "PATH", os.pathsep.join((str(windows / "System32"), str(windows)))
    )
    destination = tmp_path / "깨끗한 Windows 폴더"
    with ZipFile(ARCHIVE) as archive:
        prefix = "TropeAtlas-Windows-x64/"
        paths = [
            name.removeprefix(prefix)
            for name in archive.namelist()
            if not name.endswith("/")
        ]
        assert {path.split("/")[0] for path in paths} == {
            ".streamlit",
            "src",
            "runtime",
            "app.py",
            "LICENSE",
            "README.md",
            "AI_USAGE.md",
            "THIRD_PARTY_NOTICES.md",
            "LICENSES",
            "Start Trope Atlas.cmd",
            "launch.py",
            "실행 안내.txt",
            "examples",
        }
        assert {path for path in paths if path.startswith("LICENSES/")} == {
            "LICENSES/Apache-2.0.txt",
            "LICENSES/CC0-1.0.txt",
            "LICENSES/Expat-2.9.0.txt",
            "LICENSES/KaTeX.txt",
            "LICENSES/LLVM-22.1.0.txt",
            "LICENSES/MPL-2.0.txt",
            "LICENSES/MapLibre-GL-JS.txt",
            "LICENSES/OFL-1.1.txt",
            "LICENSES/OpenSSL-3.5.10.txt",
            "LICENSES/Plotly.js.txt",
            "LICENSES/Source-Code-Pro.txt",
            "LICENSES/Source-Sans.txt",
            "LICENSES/Source-Serif.txt",
            "LICENSES/Tcl-8.6.15.txt",
            "LICENSES/deck.gl-9.4.1.txt",
            "LICENSES/libffi-3.8.2.txt",
            "LICENSES/libjpeg-turbo-3.2.0-README.ijg.txt",
            "LICENSES/liblzma-5.8.4.txt",
            "LICENSES/zlib-1.3.1.txt",
            "LICENSES/zlib-1.4.txt",
        }
        assert {"runtime/LICENSE.txt", "runtime/Tk-license.terms"} <= set(paths)
        for path in paths:
            if path.startswith("src/") and not path.endswith(".py"):
                assert re.fullmatch(
                    r"src/trope_atlas/(?:data/demo_seed(?:_v2)?/"
                    r"(?:animated\.csv|live\.csv|manifest\.json|metadata\.json)"
                    r"|ui/copy/(?:HOME|PROJECT_INTRO|ANALYSIS_GUIDE|DATA_SELECTION)\.md)",
                    path,
                )
            assert not path.endswith((".sqlite", ".sqlite3", ".db", ".store-key"))
        assert {path for path in paths if path.startswith("examples/")} == {
            "examples/README.md",
            "examples/characters.csv",
            "examples/demo_animated.csv",
            "examples/demo_live.csv",
        }
        command = archive.read(prefix + "Start Trope Atlas.cmd")
        assert command.isascii() and b"\n" not in command.replace(b"\r\n", b"")
        archive.extractall(destination)
    return destination / "TropeAtlas-Windows-x64"


def assert_data_selection_stream(url):
    request = BackMsg()
    request.rerun_script.SetInParent()
    address = urlsplit(url)
    with connect(
        url.replace("http://", "ws://", 1) + "_stcore/stream",
        origin=f"{address.scheme}://{address.netloc}",
        subprotocols=["streamlit"],
        open_timeout=5,
        proxy=None,
    ) as session:
        session.send(request.SerializeToString())
        deadline = time.monotonic() + 25
        while (remaining := deadline - time.monotonic()) > 0:
            message = ForwardMsg.FromString(session.recv(timeout=remaining))
            if message.delta.new_element.button.label == "데이터 확인":
                return
        pytest.fail("Streamlit did not send the data selection controls")


def test_packaged_server_lifecycle(package, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(TESTS))
    monkeypatch.setenv("TROPE_ATLAS_DATA_DIR", str(package / "must-not-use"))
    monkeypatch.setenv("STREAMLIT_SERVER_ADDRESS", "0.0.0.0")
    python = package / "runtime/python.exe"
    with socket.socket() as occupied:
        occupied.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            occupied.bind(("127.0.0.1", 8501))
            occupied.listen()
        except OSError as error:
            if error.winerror != 10048:
                raise
        for attempt in range(2):
            stop = package / f"stop-{attempt}"
            command = [python, "-I", "-B", "-X", "utf8", "-c", LAUNCH, stop]
            with subprocess.Popen(
                command, cwd=package, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            ) as launcher:
                try:
                    deadline = time.monotonic() + 70
                    handoff = stop.with_suffix(".url")
                    while not handoff.exists() and launcher.poll() is None:
                        assert time.monotonic() < deadline
                        time.sleep(0.2)
                    assert launcher.poll() is None, launcher.stdout.read().decode(
                        "utf-8"
                    )
                    url = handoff.read_text(encoding="utf-8")
                    assert url.startswith("http://127.0.0.1:")
                    port = urlsplit(url).port
                    assert port != 8501
                    with urlopen(url + "_stcore/health", timeout=5) as response:
                        assert response.read().strip() == b"ok"
                    with urlopen(url, timeout=5) as response:
                        assert b"Streamlit" in response.read()
                    assert_data_selection_stream(url)
                    handoff.unlink()
                    duplicate = subprocess.run(
                        command, cwd=package, capture_output=True, timeout=10
                    )
                    assert duplicate.returncode == 0, duplicate.stdout.decode("utf-8")
                    assert handoff.read_text(encoding="utf-8") == url
                    assert launcher.poll() is None
                    handoff.unlink()
                    failed_browser = subprocess.run(
                        command,
                        cwd=package,
                        capture_output=True,
                        timeout=10,
                        env={**os.environ, "TROPE_ATLAS_TEST_BROWSER_FAILURE": "1"},
                    )
                    assert failed_browser.returncode == 1
                    assert url in failed_browser.stdout.decode("utf-8")
                    assert not handoff.exists()
                    state = package / "data/launcher-session.json"
                    original = state.read_bytes()
                    port, route, pid, folder = json.loads(original)
                    try:
                        for record in (
                            [port, route, pid, str(package.parent)],
                            [port, route, os.getpid(), folder],
                            None,
                        ):
                            if record is None:
                                state.unlink()
                            else:
                                state.write_text(json.dumps(record), encoding="utf-8")
                            rejected = subprocess.run(
                                command,
                                cwd=package,
                                capture_output=True,
                                timeout=10,
                            )
                            assert rejected.returncode == 1
                            assert url not in rejected.stdout.decode("utf-8")
                            assert not handoff.exists()
                    finally:
                        state.write_bytes(original)
                finally:
                    stop.touch()
                    launcher.wait(timeout=15)
                assert launcher.returncode == 0
                with pytest.raises(OSError):
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        pass
    assert not (package / "must-not-use").exists()


def test_packaged_demo_features(package):
    result = subprocess.run(
        [
            package / "runtime/python.exe",
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            FEATURES,
            str(TESTS),
        ],
        cwd=package,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout.decode("utf-8", errors="replace")
