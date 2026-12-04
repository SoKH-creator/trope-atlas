import csv
import io
import lzma
import zlib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from hashlib import sha256
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from zipfile import BadZipFile, ZipFile

from .identity import LEGACY_SOURCE_ID
from .model import Character, Dataset, LoadReport, Medium, SourceReport
from .paths import REPO_ROOT

type PathLike = str | Path

_COLUMNS = ("feature", "char_id", "work", "char_name")
_ALOHA_FILES: dict[Medium, str] = {
    "animated": "char_features_animated.csv",
    "live": "char_features_live.csv",
}
_FILE_MEDIA = {filename: medium for medium, filename in _ALOHA_FILES.items()}
DEFAULT_MAX_CSV_BYTES = 128 * 1024**2

# First-party authored fixtures documented in examples/README.md. Git
# checkouts may use either of the listed byte sequences (LF or CRLF).
_EXAMPLES = REPO_ROOT / "examples"
_SYNTHETIC_INPUTS = {
    _EXAMPLES / "characters.csv": (
        LEGACY_SOURCE_ID,
        frozenset(
            {
                "1866daa7f3526c3625318304912af31c04cb36e27bde82a48f74e501b5aba804",
                "b43016276ebf69b85d50acbf2acbc9524b387ec64d2d71660628c931489ed5af",
            }
        ),
    ),
    _EXAMPLES / "demo_animated.csv": (
        "synthetic:media-demo",
        frozenset(
            {
                "a3ca266e46ce9325ab2fe40bdd5a43564104b16dfc0ab1cc0c1ddebdbc7a5176",
                "d817fff0f741937d5542cb4d9bb82018193131692e2f4c9ab66b476ceead8ec4",
            }
        ),
    ),
    _EXAMPLES / "demo_live.csv": (
        "synthetic:media-demo",
        frozenset(
            {
                "8e7f78fd3ad6096c690ca1019d7127b9d4e7669a3dc22f142bc872c2fb7437ee",
                "75bedbeb4d3dafc17fad2418f89d3ffac3382a19b96ad34ab57795b50548ca55",
            }
        ),
    ),
}


class DataLoadError(ValueError):
    """An input could not be read or failed validation."""


def _approved_fixture(path: Path) -> tuple[str, frozenset[str]]:
    registration = _SYNTHETIC_INPUTS.get(path.absolute())
    if registration is None:
        raise DataLoadError(
            "SOURCE_PERMISSION_BLOCKED: use a registered synthetic fixture."
        )
    # Reject a registered filename that now redirects to another file.
    if path.resolve() != path.absolute():
        raise DataLoadError("SOURCE_PERMISSION_BLOCKED: fixture path was redirected.")
    return registration


def _verified_bytes(path: Path, hashes: frozenset[str], limit: int) -> bytes:
    _check_size(path.name, path.stat().st_size, limit)
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    _check_size(path.name, len(content), limit)
    if sha256(content).hexdigest() not in hashes:
        raise DataLoadError(
            "SOURCE_FILE_HASH_MISMATCH: restore the registered synthetic fixture."
        )
    return content


def load_csv(
    path: PathLike,
    *,
    medium: Medium | None = None,
    max_csv_bytes: int = DEFAULT_MAX_CSV_BYTES,
) -> Dataset:
    """Load one CSV, inferring medium from a recognized basename."""
    return load_csvs([path], media=[medium], max_csv_bytes=max_csv_bytes)


def load_csvs(
    paths: Iterable[PathLike],
    *,
    media: Iterable[Medium | None] | None = None,
    max_csv_bytes: int = DEFAULT_MAX_CSV_BYTES,
) -> Dataset:
    """Load and jointly validate CSVs, with optional per-path media."""
    files = tuple(map(Path, paths))
    selections = (None,) * len(files) if media is None else tuple(media)
    if len(selections) != len(files):
        raise DataLoadError("Supply one medium per CSV.")
    approvals = tuple(_approved_fixture(path) for path in files)
    builder = _DatasetBuilder()
    for path, selection, (source_id, hashes) in zip(
        files, selections, approvals, strict=True
    ):
        inferred = _FILE_MEDIA.get(path.name)
        if selection not in (None, "animated", "live", "unknown"):
            raise DataLoadError(f"{path}: invalid medium {selection!r}.")
        if inferred and selection not in (None, inferred):
            raise DataLoadError(f"{path}: filename identifies medium as {inferred!r}.")
        try:
            content = _verified_bytes(path, hashes, max_csv_bytes)
            with io.TextIOWrapper(
                io.BytesIO(content), encoding="utf-8-sig", newline=""
            ) as stream:
                builder.read(
                    stream, str(path), inferred or selection or "unknown", source_id
                )
        except (OSError, UnicodeError, csv.Error) as error:
            raise DataLoadError(f"{path}: {error}") from error
    return builder.finish()


def load_aloha_zip(
    path: PathLike,
    *,
    media: Iterable[Medium] = ("animated", "live"),
    max_csv_bytes: int = DEFAULT_MAX_CSV_BYTES,
) -> Dataset:
    """Load selected ALOHA CSV members directly from a ZIP archive."""
    selected = tuple(dict.fromkeys(media))
    if any(medium not in _ALOHA_FILES for medium in selected):
        raise DataLoadError("ALOHA ZIP media must be 'animated' or 'live'.")
    path = Path(path)
    source_id, hashes = _approved_fixture(path)
    builder = _DatasetBuilder()
    source = str(path)
    try:
        content = _verified_bytes(path, hashes, DEFAULT_MAX_CSV_BYTES)
        with ZipFile(io.BytesIO(content)) as archive:
            members = defaultdict(list)
            for member in archive.infolist():
                if not member.is_dir():
                    basename = PurePosixPath(member.filename.replace("\\", "/")).name
                    members[basename].append(member)
            targets = []
            for medium in selected:
                filename = _ALOHA_FILES[medium]
                matches = members[filename]
                if not matches:
                    raise DataLoadError(f"{path}: missing ZIP member {filename}.")
                if len(matches) > 1:
                    raise DataLoadError(
                        f"{path}: duplicate or ambiguous ZIP member {filename}."
                    )
                member = matches[0]
                _check_size(
                    f"{path}!{member.filename}", member.file_size, max_csv_bytes
                )
                targets.append((medium, member))
            for medium, member in targets:
                source = f"{path}!{member.filename}"
                with (
                    archive.open(member) as raw,
                    io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream,
                ):
                    builder.read(stream, source, medium, source_id)
    except (
        BadZipFile,
        OSError,
        RuntimeError,
        EOFError,
        csv.Error,
        ValueError,
        zlib.error,
        lzma.LZMAError,
    ) as error:
        if isinstance(error, DataLoadError):
            raise
        raise DataLoadError(f"{source}: {error}") from error
    return builder.finish()


def _check_size(source: str, size: int, limit: int) -> None:
    if size > limit:
        raise DataLoadError(f"{source}: CSV size {size} exceeds {limit} bytes.")


def _freeze_index[K](index: dict[K, set[str]]) -> MappingProxyType[K, frozenset[str]]:
    return MappingProxyType({key: frozenset(values) for key, values in index.items()})


class _DatasetBuilder:
    def __init__(self) -> None:
        self.characters: dict[tuple[str, str], Character] = {}
        self.character_to_tropes: dict[tuple[str, str], set[str]] = {}
        self.trope_names: dict[str, str] = {}
        self.sources: list[SourceReport] = []

    def read(
        self, stream: Iterable[str], source: str, medium: Medium, source_id: str
    ) -> None:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        missing = [column for column in _COLUMNS if column not in header]
        if missing:
            raise DataLoadError(
                f"{source}: missing required columns: {', '.join(missing)}."
            )
        if len(set(header)) != len(header):
            raise DataLoadError(f"{source}: duplicate CSV column names.")
        feature_col, id_col, work_col, name_col = map(header.index, _COLUMNS)
        rows = duplicates = 0
        for row in reader:
            if len(row) != len(header):
                raise DataLoadError(
                    f"{source}:{reader.line_num}: wrong number of CSV fields."
                )
            feature, char_id, work, name = (
                row[feature_col],
                row[id_col],
                row[work_col],
                row[name_col],
            )
            for column, value in zip(
                _COLUMNS, (feature, char_id, work, name), strict=True
            ):
                if not value.strip():
                    raise DataLoadError(
                        f"{source}:{reader.line_num}: empty or blank {column}."
                    )
            key = (source_id, char_id)
            existing = self.characters.get(key)
            if existing is None:
                self.characters[key] = Character(
                    char_id, name, work, medium, source_id=source_id
                )
                self.character_to_tropes[key] = set()
            elif existing.medium != medium:
                raise DataLoadError(
                    f"{source}:{reader.line_num}: character ID {char_id!r} conflicts across media."
                )
            elif existing.work != work or existing.char_name != name:
                raise DataLoadError(
                    f"{source}:{reader.line_num}: inconsistent metadata for character ID {char_id!r}."
                )
            tropes = self.character_to_tropes[key]
            rows += 1
            if feature in tropes:
                duplicates += 1
            else:
                tropes.add(self.trope_names.setdefault(feature, feature))
        self.sources.append(SourceReport(source, medium, rows, duplicates))

    def finish(self) -> Dataset:
        multiple_sources = len({c.source_id for c in self.characters.values()}) > 1
        characters = {}
        character_to_tropes = {}
        trope_index = defaultdict(set)
        work_index = defaultdict(set)
        medium_index = defaultdict(set)
        for key, tropes in self.character_to_tropes.items():
            character = self.characters[key]
            if multiple_sources:
                character = replace(
                    character,
                    char_id=character.internal_id,
                    source_char_id=character.char_id,
                )
            char_id = character.char_id
            characters[char_id] = character
            character_to_tropes[char_id] = tropes
            work_index[character.work].add(char_id)
            medium_index[character.medium].add(char_id)
            for trope in tropes:
                trope_index[trope].add(char_id)
        return Dataset(
            characters=MappingProxyType(characters),
            character_to_tropes=_freeze_index(character_to_tropes),
            trope_to_characters=_freeze_index(trope_index),
            work_to_characters=_freeze_index(work_index),
            medium_to_characters=_freeze_index(medium_index),
            report=LoadReport(
                tuple(self.sources),
                len(self.characters),
                len(work_index),
                len(trope_index),
            ),
        )
