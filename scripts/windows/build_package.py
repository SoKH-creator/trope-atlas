"""Build the offline Windows x64 ZIP with a uv-managed CPython runtime."""

import argparse
import os
import platform
import shutil
import struct
import subprocess
import sys
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
NAME = "TropeAtlas-Windows-x64"
PYTHON_VERSION = (3, 12, 16)
PYTHON_BUILD = "20261201"
LICENSE_PATHS = (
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
)
APP_PATHS = (
    "app.py",
    ".streamlit/config.toml",
    "LICENSE",
    *LICENSE_PATHS,
    "THIRD_PARTY_NOTICES.md",
    "README.md",
    "AI_USAGE.md",
    "src/trope_atlas",
    "examples/README.md",
    "examples/characters.csv",
    "examples/demo_animated.csv",
    "examples/demo_live.csv",
)
DEMO_DIRS = {
    Path("src/trope_atlas/data/demo_seed"),
    Path("src/trope_atlas/data/demo_seed_v2"),
}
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
    entries = set(tracked.stdout.decode("utf-8").split("\0")) - {""}
    missing = set(APP_PATHS) - {"src/trope_atlas"} - entries
    if missing:
        raise ValueError(f"Missing tracked application files: {', '.join(sorted(missing))}")
    for entry in sorted(entries):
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
                relative.parent in DEMO_DIRS
                and relative.name in {"animated.csv", "live.csv", "manifest.json", "metadata.json"}
            )
        ):
            raise ValueError(f"Unexpected application file: {relative}")
        source = ROOT / relative
        if source.resolve() != source:
            raise ValueError(f"Unexpected linked application file: {relative}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def stage_package(uv, work, offline):
    source = Path(sys.base_prefix)
    build_marker = source / "BUILD"
    if not build_marker.is_file() or build_marker.read_text(encoding="ascii").strip() != PYTHON_BUILD:
        raise ValueError(f"Expected audited CPython standalone build {PYTHON_BUILD}.")
    package = work / NAME
    runtime = package / "runtime"
    runtime.mkdir(parents=True)
    for name in RUNTIME_FILES:
        shutil.copyfile(source / name, runtime / name)
    shutil.copyfile(source / "tcl/tk8.6/license.terms", runtime / "Tk-license.terms")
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
    dependencies = work / "dependencies/Lib/site-packages"
    verify_wheel_licenses(dependencies)
    shutil.move(dependencies, runtime / "Lib/site-packages")
    copy_app(package)
    for name in ("Start Trope Atlas.cmd", "launch.py", "실행 안내.txt"):
        shutil.copyfile(Path(__file__).with_name(name), package / name)
    return package


def verify_wheel_licenses(dependencies):
    for distribution in distributions(path=[str(dependencies)]):
        name = distribution.metadata["Name"]
        files = distribution.files or ()
        metadata_dir = next(
            (
                file.parent for file in files
                if file.name == "METADATA" and file.parent.suffix == ".dist-info"
            ),
            None,
        )
        if metadata_dir is None:
            raise ValueError(f"Missing wheel metadata for {name}")
        declared = distribution.metadata.get_all("License-File") or ()
        for filename in declared:
            if not distribution.locate_file(metadata_dir / "licenses" / filename).is_file():
                raise ValueError(f"Missing declared license for {name}: {filename}")
        if any(
            file.is_relative_to(metadata_dir)
            and file.name.upper().startswith(("LICENSE", "LICENCE", "COPYING"))
            and distribution.locate_file(file).is_file()
            for file in files
        ):
            continue
        if (name.lower(), distribution.version) == ("streamlit", "1.68.0"):
            # This wheel declares Apache-2.0 but ships no standalone license text.
            # The application copies the text into LICENSES and credits Streamlit
            # in THIRD_PARTY_NOTICES.md.
            continue
        raise ValueError(f"Missing wheel license for {name} {distribution.version}")


def build(uv, output, offline):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="build-", dir=output) as temporary:
        work = Path(temporary)
        stage_package(uv, work, offline)
        archive = shutil.make_archive(str(work / NAME), "zip", work, NAME)
        return Path(archive).replace(output / f"{NAME}.zip")


def main():
    if (
        sys.platform != "win32"
        or sys.version_info[:3] != PYTHON_VERSION
        or struct.calcsize("P") != 8
        or platform.machine().upper() != "AMD64"
    ):
        raise SystemExit("Run this builder with uv-managed Windows x64 CPython 3.12.16.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uv", default="uv", help="Path to uv executable")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--offline", action="store_true", help="Use only cached wheels")
    args = parser.parse_args()
    print(build(args.uv, args.output.resolve(), args.offline))


if __name__ == "__main__":
    main()
