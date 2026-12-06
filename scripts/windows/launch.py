"""Start and stop the bundled Streamlit server from a Windows console."""

import contextlib
import http.client
import msvcrt
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORTS = range(8501, 8511)
STARTUP_TIMEOUT = 60

# Isolated Python ignores PYTHONPATH. Add only the bundled application source.
SERVER_CODE = """
import sys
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


def healthy(port):
    connection = http.client.HTTPConnection(HOST, port, timeout=0.5)
    try:
        connection.request("GET", "/_stcore/health")
        response = connection.getresponse()
        return response.status == 200 and response.read(16).strip() == b"ok"
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


@contextlib.contextmanager
def server(port, data, log):
    env = {key: value for key, value in os.environ.items() if not key.startswith("STREAMLIT_")}
    env["TROPE_ATLAS_DATA_DIR"] = str(data)
    # Keep Streamlit's global configuration and Numba's cache inside this package.
    env["USERPROFILE"] = str(data)
    env["NUMBA_CACHE_DIR"] = str(data / "numba-cache")
    with subprocess.Popen(
        [
            sys.executable, "-I", "-B", "-X", "utf8", "-c", SERVER_CODE,
            str(ROOT / "src"), "run", str(ROOT / "app.py"),
            f"--server.address={HOST}", f"--server.port={port}",
            "--server.headless=true", "--server.fileWatcherType=none",
            "--browser.gatherUsageStats=false",
        ],
        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def wait_until_ready(process, port):
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while time.monotonic() < deadline and process.poll() is None:
        if healthy(port) and process.poll() is None:
            return True
        time.sleep(0.2)
    return False


def run(data):
    log_path = data / "launcher.log"
    print("Trope Atlas를 시작합니다. 잠시 기다려 주세요.", flush=True)
    with log_path.open("wb") as log:
        for port in PORTS:
            if not available(port):
                continue
            with server(port, data, log) as process:
                if not wait_until_ready(process, port):
                    if process.poll() is not None and not available(port):
                        continue
                    raise RuntimeError("서버를 시작하지 못했습니다. 실행 기록을 확인하세요.")
                url = f"http://{HOST}:{port}"
                print(f"접속 주소: {url}\n이 창에서 Enter 키를 누르면 종료합니다.", flush=True)
                try:
                    os.startfile(url)
                except OSError:
                    print("기본 브라우저를 열 수 없습니다. 위 주소를 브라우저에 입력하세요.")
                while process.poll() is None:
                    if msvcrt.kbhit() and msvcrt.getwch() == "\r":
                        return
                    time.sleep(0.2)
                raise RuntimeError("서버가 예기치 않게 종료되었습니다. 실행 기록을 확인하세요.")
    raise RuntimeError("사용 가능한 포트가 없습니다 (8501–8510). 다른 로컬 서버를 종료하세요.")


def main():
    data = ROOT / "data"
    try:
        data.mkdir(exist_ok=True)
        with (data / "launcher.lock").open("a+b") as lock:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                print("이 폴더에서 이미 Trope Atlas가 실행 중입니다. 기존 창을 이용하세요.")
                return 1
            run(data)
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"Trope Atlas 실행 오류: {error}\n실행 기록: {data / 'launcher.log'}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
