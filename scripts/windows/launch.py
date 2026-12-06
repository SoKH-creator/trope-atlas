"""Start and stop the bundled Streamlit server from a Windows console."""

import contextlib
import errno
import http.client
import json
import msvcrt
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORTS = range(8501, 8511)
STARTUP_TIMEOUT = 60
NO_ACTIVE_LAUNCHER = 3

# Isolated Python ignores PYTHONPATH. Add only the bundled application source.
SERVER_CODE = """
import _winapi
import json
import msvcrt
import os
import sys
import threading
import time
from pathlib import Path

def watch_launcher():
    # A blocking read on Windows stdin can stall NumPy's native initialization.
    # The launcher only closes the pipe, so poll it without consuming any data.
    pipe = msvcrt.get_osfhandle(0)
    try:
        while True:
            _winapi.PeekNamedPipe(pipe, 0)
            time.sleep(0.2)
    finally:
        os._exit(0)

threading.Thread(target=watch_launcher, daemon=True).start()
record, port, route, folder = sys.argv[1:5]
del sys.argv[1:5]
Path(record).write_text(json.dumps([int(port), route, os.getpid(), folder]), encoding="utf-8")
sys.path.insert(0, sys.argv.pop(1))
from streamlit.web.cli import main
sys.exit(main())
"""


def available(port):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
        return True


def healthy(port, route):
    connection = http.client.HTTPConnection(HOST, port, timeout=0.5)
    try:
        connection.request("GET", f"/{route}/_stcore/health")
        response = connection.getresponse()
        return response.status == 200 and response.read(16).strip() == b"ok"
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


@contextlib.contextmanager
def server(port, route, data, log, record):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("STREAMLIT_")
    }
    env["TROPE_ATLAS_DATA_DIR"] = str(data)
    # Keep Streamlit's global configuration and Numba's cache inside this package.
    env["USERPROFILE"] = str(data)
    env["NUMBA_CACHE_DIR"] = str(data / "numba-cache")
    with subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            SERVER_CODE,
            str(record),
            str(port),
            route,
            str(ROOT),
            str(ROOT / "src"),
            "run",
            str(ROOT / "app.py"),
            f"--server.address={HOST}",
            f"--server.port={port}",
            f"--server.baseUrlPath={route}",
            "--server.headless=true",
            "--server.fileWatcherType=none",
            "--browser.gatherUsageStats=false",
        ],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.stdin.close()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=10)


def wait_until_ready(process, port, route, record):
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline and process.poll() is None:
        if record.is_file() and healthy(port, route):
            try:
                recorded_port, recorded_route, pid, _ = json.loads(
                    record.read_text(encoding="utf-8")
                )
            except (OSError, ValueError):
                pass
            else:
                if (recorded_port, recorded_route) == (port, route) and owns_listener(
                    port, pid
                ):
                    return process.poll() is None
        time.sleep(0.2)
    return False


def owns_listener(port, pid):
    result = subprocess.run(
        [
            str(Path(os.environ["SystemRoot"]) / "System32/netstat.exe"),
            "-ano",
            "-p",
            "tcp",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=5,
        check=False,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return result.returncode == 0 and any(
        len(fields) == 5
        and fields[:3] == [b"TCP", f"{HOST}:{port}".encode(), b"0.0.0.0:0"]
        and fields[-1] == str(pid).encode()
        for fields in (line.split() for line in result.stdout.splitlines())
    )


def open_browser(url):
    try:
        os.startfile(url)
        return True
    except OSError:
        print(
            "기본 브라우저를 열 수 없습니다. 위 주소를 복사해 브라우저에 입력하세요.",
            flush=True,
        )
        return False


def reconnect(state):
    try:
        port, route, pid, folder = json.loads(state.read_text(encoding="utf-8"))
        valid = (
            isinstance(folder, str)
            and Path(folder) == ROOT
            and type(port) is int
            and port in PORTS
            and type(pid) is int
            and pid > 0
            and isinstance(route, str)
            and len(route) == 32
            and all(char in "0123456789abcdef" for char in route)
        )
        if valid and healthy(port, route) and owns_listener(port, pid):
            url = f"http://{HOST}:{port}/{route}/"
            print(
                f"실행 중인 Trope Atlas에 다시 연결합니다.\n접속 주소: {url}",
                flush=True,
            )
            if not open_browser(url):
                return 1
            if sys.stdin.isatty():
                input(
                    "Enter 키를 누르면 이 안내를 닫습니다. 종료는 최초 실행 창에서 하세요."
                )
            return 0
    except FileNotFoundError:
        print(
            "이 폴더에서 Trope Atlas 서버를 시작하고 있습니다. 잠시 후 다시 실행하세요."
        )
        return 1
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    print(
        "기존 서버의 정상 동작을 확인하지 못했습니다. 최초 실행 창과 실행 기록을 확인하세요."
    )
    return 1


def run(data, state):
    log_path = data / "launcher.log"
    print("Trope Atlas를 시작합니다. 잠시 기다려 주세요.", flush=True)
    with log_path.open("wb") as log:
        for port in PORTS:
            if not available(port):
                continue
            route = secrets.token_hex(16)
            temporary = state.with_suffix(".tmp")
            with server(port, route, data, log, temporary) as process:
                if not wait_until_ready(process, port, route, temporary):
                    if process.poll() is not None and not available(port):
                        continue
                    raise RuntimeError(
                        "서버를 시작하지 못했습니다. 실행 기록을 확인하세요."
                    )
                # A Windows venv may start the server through a Python redirector.
                # The server itself records the PID that actually owns the socket.
                temporary.replace(state)
                url = f"http://{HOST}:{port}/{route}/"
                print(
                    f"접속 주소: {url}\n이 창에서 Enter 키를 누르면 종료합니다.",
                    flush=True,
                )
                open_browser(url)
                while process.poll() is None:
                    if msvcrt.kbhit() and msvcrt.getwch() == "\r":
                        return
                    time.sleep(0.2)
                raise RuntimeError(
                    "서버가 예기치 않게 종료되었습니다. 실행 기록을 확인하세요."
                )
    raise RuntimeError(
        "사용 가능한 포트가 없습니다 (8501–8510). 다른 로컬 서버를 종료하세요."
    )


def main():
    data = ROOT / "data"
    state = data / "launcher-session.json"
    try:
        data.mkdir(exist_ok=True)
        with (data / "launcher.lock").open("a+b") as lock:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                if error.errno != errno.EACCES:
                    raise
                return reconnect(state)
            if sys.argv[1:] == ["--reconnect"]:
                return NO_ACTIVE_LAUNCHER
            if state.exists():
                print(
                    "이전 실행 기록을 정리하고 Trope Atlas를 다시 시작합니다.",
                    flush=True,
                )
            state.unlink(missing_ok=True)
            try:
                run(data, state)
            finally:
                state.unlink(missing_ok=True)
                state.with_suffix(".tmp").unlink(missing_ok=True)
    except (KeyboardInterrupt, EOFError):
        pass
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(
            f"Trope Atlas 실행 오류: {error}\n실행 기록: {data / 'launcher.log'}",
            flush=True,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
