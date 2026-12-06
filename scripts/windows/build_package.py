"""Build the offline Windows x64 ZIP with a uv-managed CPython runtime."""

import argparse
import os
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
NAME = "TropeAtlas-Windows-x64"
APP_PATHS = (
    "app.py",
    ".streamlit/config.toml",
    "LICENSE",
    "README.md",
    "AI_USAGE.md",
    "src/trope_atlas",
    "examples/README.md",
    "examples/characters.csv",
    "examples/demo_animated.csv",
    "examples/demo_live.csv",
)
RUNTIME_FILES = (
    "python.exe",
    "python3.dll",
    "python312.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "LICENSE.txt",
)


def run(*args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def copy_app(destination):
    tracked = run("git", "ls-files", "-z", "--", *APP_PATHS, capture_output=True)
    for entry in tracked.stdout.decode("utf-8").split("\0"):
        if not entry:
            continue
        relative = Path(entry)
        if relative.parts[0] == "src" and not (
            relative.suffix == ".py"
            or (
                relative.parent == Path("src/trope_atlas/ui/copy")
                and relative.name
                in {
                    "HOME.md",
                    "PROJECT_INTRO.md",
                    "ANALYSIS_GUIDE.md",
                    "DATA_SELECTION.md",
                }
            )
            or (
                relative.parent.name in {"demo_seed", "demo_seed_v2"}
                and relative.name in {"animated.csv", "live.csv", "manifest.json", "metadata.json"}
            )
        ):
            raise ValueError(f"Unexpected application file: {relative}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)


def build(uv, output, offline):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="build-", dir=output) as temporary:
        work = Path(temporary)
        package = work / NAME
        runtime = package / "runtime"
        runtime.mkdir(parents=True)
        source = Path(sys.base_prefix)
        for name in RUNTIME_FILES:
            shutil.copyfile(source / name, runtime / name)
        ignored = shutil.ignore_patterns("__pycache__", "*.pyc", "site-packages", "ensurepip")
        for name in ("DLLs", "Lib"):
            shutil.copytree(source / name, runtime / name, ignore=ignored)

        env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
        env["UV_PROJECT_ENVIRONMENT"] = str(work / "dependencies")
        env["UV_NO_ENV_FILE"] = "1"
        options = ["--offline"] if offline else []
        run(
            uv, "--no-config", "sync", "--locked", "--no-dev",
            "--no-install-project", "--no-build", "--link-mode", "copy",
            "--python", source / "python.exe", *options, env=env,
        )
        shutil.move(work / "dependencies/Lib/site-packages", runtime / "Lib/site-packages")
        copy_app(package)
        for name in ("Start Trope Atlas.cmd", "launch.py", "실행 안내.txt"):
            shutil.copyfile(Path(__file__).with_name(name), package / name)
        archive = shutil.make_archive(str(work / NAME), "zip", work, NAME)
        return Path(archive).replace(output / f"{NAME}.zip")


def main():
    if (
        sys.platform != "win32"
        or sys.version_info[:2] != (3, 12)
        or struct.calcsize("P") != 8
        or platform.machine().upper() != "AMD64"
    ):
        raise SystemExit("Run this builder with uv-managed Windows x64 CPython 3.12.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uv", default="uv", help="Path to uv executable")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--offline", action="store_true", help="Use only cached wheels")
    args = parser.parse_args()
    print(build(args.uv, args.output.resolve(), args.offline))


if __name__ == "__main__":
    main()
