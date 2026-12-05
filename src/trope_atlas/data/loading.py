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

from .demo import DEMO_V2_SOURCE, validate_demo_v2
from .model import Character, Dataset, LoadReport, Medium, SourceReport
from .permissions import CSV_FIELDS, LOCAL_ANALYSIS, DataLoadError, Grant, _authorize

type PathLike = str | Path

_ALOHA_FILES: dict[Medium, str] = {
    "animated": "char_features_animated.csv",
    "live": "char_features_live.csv",
}
_FILE_MEDIA = {filename: medium for medium, filename in _ALOHA_FILES.items()}
DEFAULT_MAX_CSV_BYTES = 128 * 1024**2
DEFAULT_MAX_ZIP_BYTES = 512 * 1024**2


def _verified_bytes(
    grant: Grant, limit: int, *, kind: str = "CSV"
) -> tuple[bytes, str]:
    path = grant.path
    _check_size(path.name, path.stat().st_size, limit, kind)
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    _check_size(path.name, len(content), limit, kind)
    digest = sha256(content).hexdigest()
    if digest not in grant.hashes:
        raise DataLoadError("SOURCE_FILE_HASH_MISMATCH: restore the approved input.")
    return content, digest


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
    approvals = tuple(_authorize(path, LOCAL_ANALYSIS) for path in files)
    if any(grant.source_id == DEMO_V2_SOURCE for grant in approvals):
        validate_demo_v2()
    builder = _DatasetBuilder()
    for grant, selection in zip(approvals, selections, strict=True):
        medium = _csv_medium(grant.path, selection)
        content, _ = _csv_bytes(grant, max_csv_bytes)
        _parse_csv(builder, grant, medium, content)
    return builder.finish(approvals)


def _csv_medium(path: Path, selection: Medium | None) -> Medium:
    inferred = _FILE_MEDIA.get(path.name)
    if selection not in (None, "animated", "live", "unknown"):
        raise DataLoadError(f"{path.name}: invalid medium {selection!r}.")
    if inferred and selection not in (None, inferred):
        raise DataLoadError(f"{path.name}: filename identifies medium as {inferred!r}.")
    return inferred or selection or "unknown"


def _csv_bytes(grant: Grant, limit: int) -> tuple[bytes, str]:
    try:
        return _verified_bytes(grant, limit)
    except OSError as error:
        raise DataLoadError(f"SOURCE_FILE_UNREADABLE: {grant.path.name}") from error


def _parse_csv(
    builder: "_DatasetBuilder", grant: Grant, medium: Medium, content: bytes
) -> None:
    try:
        with io.TextIOWrapper(
            io.BytesIO(content), encoding="utf-8-sig", newline=""
        ) as stream:
            builder.read(stream, str(grant.path), medium, grant.source_id)
    except UnicodeError as error:
        raise DataLoadError(
            f"CSV_ENCODING_INVALID: {grant.path.name}: {error}"
        ) from error


def load_aloha_zip(
    path: PathLike,
    *,
    media: Iterable[Medium] = ("animated", "live"),
    max_csv_bytes: int = DEFAULT_MAX_CSV_BYTES,
    max_zip_bytes: int = DEFAULT_MAX_ZIP_BYTES,
) -> Dataset:
    """Load selected ALOHA CSV members directly from a ZIP archive."""
    selected = tuple(dict.fromkeys(media))
    if any(medium not in _ALOHA_FILES for medium in selected):
        raise DataLoadError("ALOHA ZIP media must be 'animated' or 'live'.")
    path = Path(path)
    grant = _authorize(path, LOCAL_ANALYSIS)
    builder = _DatasetBuilder()
    source = path.name
    try:
        content, _ = _verified_bytes(grant, max_zip_bytes, kind="ZIP")
        with ZipFile(io.BytesIO(content)) as archive:
            members = defaultdict(list)
            paths = set()
            for member in archive.infolist():
                name = member.orig_filename.replace(chr(92), "/")
                member_path = PurePosixPath(name)
                if (
                    not member_path.parts
                    or member_path.is_absolute()
                    or ".." in member_path.parts
                    or ":" in name
                    or chr(0) in name
                ):
                    raise DataLoadError("ZIP_PATH_INVALID: unsafe archive member.")
                normalized = member_path.as_posix()
                if normalized in paths:
                    raise DataLoadError(
                        f"duplicate or ambiguous ZIP member {normalized}."
                    )
                paths.add(normalized)
                if not member.is_dir():
                    members[member_path.name].append(member)
            targets = []
            for medium in selected:
                filename = _ALOHA_FILES[medium]
                matches = members[filename]
                if not matches:
                    raise DataLoadError(f"{path.name}: missing ZIP member {filename}.")
                if len(matches) > 1:
                    raise DataLoadError(
                        f"{path.name}: duplicate or ambiguous ZIP member {filename}."
                    )
                member = matches[0]
                _check_size(
                    f"{path.name}!{member.filename}", member.file_size, max_csv_bytes
                )
                targets.append((medium, member))
            for medium, member in targets:
                source = f"{path.name}!{member.filename}"
                with archive.open(member) as raw:
                    member_bytes = raw.read(max_csv_bytes + 1)
                _check_size(source, len(member_bytes), max_csv_bytes)
                with io.TextIOWrapper(
                    io.BytesIO(member_bytes), encoding="utf-8-sig", newline=""
                ) as stream:
                    builder.read(
                        stream, f"{path}!{member.filename}", medium, grant.source_id
                    )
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
    return builder.finish((grant,))


def _check_size(source: str, size: int, limit: int, kind: str = "CSV") -> None:
    if limit < 1:
        raise DataLoadError(f"{kind} size limit must be positive.")
    if size > limit:
        raise DataLoadError(f"{source}: {kind} size {size} exceeds {limit} bytes.")


def _freeze_index[K](index: dict[K, set[str]]) -> MappingProxyType[K, frozenset[str]]:
    return MappingProxyType({key: frozenset(values) for key, values in index.items()})


def _csv_rows(records, name: str):
    try:
        for row in records:
            yield records.line_num, row
    except csv.Error as error:
        raise DataLoadError(
            f"CSV_ROW_INVALID: {name}:{records.line_num}: {error}."
        ) from error


class _DatasetBuilder:
    def __init__(self, *, track_evidence: bool = False) -> None:
        self.track_evidence = track_evidence
        self.evidence: dict[tuple[tuple[str, str], str, int], int] = {}
        self.rows_read = 0
        self.characters: dict[tuple[str, str], Character] = {}
        self.character_to_tropes: dict[tuple[str, str], set[str]] = {}
        self.trope_names: dict[str, str] = {}
        self.sources: list[SourceReport] = []

    def read(
        self, stream: Iterable[str], source: str, medium: Medium, source_id: str
    ) -> None:
        label = Path(source).name
        records = csv.reader(stream, strict=True)
        reader = _csv_rows(records, label)
        _, header = next(reader, (0, []))
        missing = [column for column in CSV_FIELDS if column not in header]
        if missing:
            raise DataLoadError(
                f"CSV_REQUIRED_COLUMN_MISSING: {label}: missing required columns: {', '.join(missing)}."
            )
        if len(set(header)) != len(header):
            raise DataLoadError(f"{label}: duplicate CSV column names.")
        feature_col, id_col, work_col, name_col = map(header.index, CSV_FIELDS)
        rows = duplicates = 0
        for row_number, row in reader:
            self.rows_read += 1
            if len(row) != len(header):
                raise DataLoadError(
                    f"CSV_ROW_WIDTH_INVALID: {label}:{row_number}: wrong number of CSV fields."
                )
            feature, char_id, work, name = (
                row[feature_col],
                row[id_col],
                row[work_col],
                row[name_col],
            )
            for column, value in zip(
                CSV_FIELDS, (feature, char_id, work, name), strict=True
            ):
                if not value.strip():
                    raise DataLoadError(
                        f"CSV_EMPTY_REQUIRED_VALUE: {label}:{row_number}: empty or blank {column}."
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
                    f"CHARACTER_ID_METADATA_CONFLICT: {label}:{row_number}: conflicts across media."
                )
            elif existing.work != work or existing.char_name != name:
                raise DataLoadError(
                    f"CHARACTER_ID_METADATA_CONFLICT: {label}:{row_number}: inconsistent metadata."
                )
            if self.track_evidence:
                self.evidence.setdefault((key, feature, len(self.sources)), row_number)
            tropes = self.character_to_tropes[key]
            rows += 1
            if feature in tropes:
                duplicates += 1
            else:
                tropes.add(self.trope_names.setdefault(feature, feature))
        self.sources.append(SourceReport(source, medium, rows, duplicates))

    def finish(
        self, grants: tuple[Grant, ...] = (), *, canonical: bool = False
    ) -> Dataset:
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
            _grants=grants,
            canonical=canonical,
            report=LoadReport(
                tuple(self.sources),
                len(self.characters),
                len(work_index),
                len(trope_index),
            ),
        )
