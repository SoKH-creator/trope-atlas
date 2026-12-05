"""Remember a startup choice locally without persisting a permission receipt."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from trope_atlas.data.paths import resolve_data_dir


def _settings_path():
    return resolve_data_dir() / ".trope-atlas-start.json"


def _location_digest() -> str:
    return sha256(str(resolve_data_dir()).encode()).hexdigest()


def load_start_choice(allowed: tuple[str, ...]) -> str | None:
    try:
        path = _settings_path()
        with path.open("rb") as stream:
            payload = json.loads(stream.read(4096))
    except FileNotFoundError:
        return None
    except (UnicodeError, ValueError) as error:
        raise ValueError("저장된 시작 설정을 읽을 수 없습니다.") from error
    if (
        not isinstance(payload, dict)
        or payload.get("version") != 1
        or payload.get("location") != _location_digest()
        or payload.get("source") not in allowed
    ):
        raise ValueError(
            "저장된 시작 설정이 현재 위치 또는 데이터 선택과 일치하지 않습니다."
        )
    return payload["source"]


def save_start_choice(source: str) -> None:
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "source": source, "location": _location_digest()}
    with NamedTemporaryFile(
        mode="w", dir=path.parent, delete=False, encoding="utf-8"
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(payload, stream, ensure_ascii=False)
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
