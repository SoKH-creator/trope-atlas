import csv
import io
import lzma
import zlib
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from zipfile import BadZipFile, ZipFile

from .model import Character, Dataset, LoadReport, Medium, SourceReport

type PathLike = str | Path

_COLUMNS = ("feature", "char_id", "work", "char_name")
_ALOHA_FILES: dict[Medium, str] = {
    "animated": "char_features_animated.csv",
    "live": "char_features_live.csv",
}
_FILE_MEDIA = {filename: medium for medium, filename in _ALOHA_FILES.items()}
DEFAULT_MAX_CSV_BYTES = 128 * 1024**2


class DataLoadError(ValueError):
    """An input could not be read or failed validation."""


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
    builder = _DatasetBuilder()
    for path, selection in zip(files, selections, strict=True):
        inferred = _FILE_MEDIA.get(path.name)
        if selection not in (None, "animated", "live", "unknown"):
            raise DataLoadError(f"{path}: invalid medium {selection!r}.")
        if inferred and selection not in (None, inferred):
            raise DataLoadError(f"{path}: filename identifies medium as {inferred!r}.")
        try:
            _check_size(str(path), path.stat().st_size, max_csv_bytes)
            with path.open(encoding="utf-8-sig", newline="") as stream:
                builder.read(stream, str(path), inferred or selection or "unknown")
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
    builder = _DatasetBuilder()
    source = str(path)
    try:
        with ZipFile(path) as archive:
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
                    builder.read(stream, source, medium)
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
        self.characters: dict[str, Character] = {}
        self.character_to_tropes: dict[str, set[str]] = {}
        self.trope_names: dict[str, str] = {}
        self.sources: list[SourceReport] = []

    def read(self, stream: Iterable[str], source: str, medium: Medium) -> None:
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
            existing = self.characters.get(char_id)
            if existing is None:
                self.characters[char_id] = Character(char_id, name, work, medium)
                self.character_to_tropes[char_id] = set()
            elif existing.medium != medium:
                raise DataLoadError(
                    f"{source}:{reader.line_num}: character ID {char_id!r} conflicts across media."
                )
            elif existing.work != work or existing.char_name != name:
                raise DataLoadError(
                    f"{source}:{reader.line_num}: inconsistent metadata for character ID {char_id!r}."
                )
            tropes = self.character_to_tropes[char_id]
            rows += 1
            if feature in tropes:
                duplicates += 1
            else:
                tropes.add(self.trope_names.setdefault(feature, feature))
        self.sources.append(SourceReport(source, medium, rows, duplicates))

    def finish(self) -> Dataset:
        trope_index = defaultdict(set)
        work_index = defaultdict(set)
        medium_index = defaultdict(set)
        for char_id, tropes in self.character_to_tropes.items():
            character = self.characters[char_id]
            work_index[character.work].add(char_id)
            medium_index[character.medium].add(char_id)
            for trope in tropes:
                trope_index[trope].add(char_id)
        return Dataset(
            characters=MappingProxyType(self.characters),
            character_to_tropes=_freeze_index(self.character_to_tropes),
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
