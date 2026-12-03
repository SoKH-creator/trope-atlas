# 로컬 데이터

사용 권한을 가진 ALOHA 원본과 추출 CSV는 이 폴더의 `raw/`에 보관합니다. 분석 캐시는 `cache/`, 내보낸 결과는 `results/`에 보관합니다. 두 경로 모두 저장소 루트 기준입니다. 공개용 예제는 `examples/`에 있습니다.

시작 화면의 **로컬 ALOHA**는 `data/raw/raw_data.zip`이 있으면 ZIP에서 대상 CSV 두 개를 직접 읽습니다. ZIP이 없으면 같은 폴더의 `char_features_animated.csv`와 `char_features_live.csv` 중 존재하는 파일을 읽습니다.

## Python API

```python
from trope_atlas.data import load_aloha_zip, load_csv, load_csvs

example = load_csv("examples/characters.csv")
data = load_aloha_zip("data/raw/raw_data.zip")
animated = load_aloha_zip("data/raw/raw_data.zip", media=["animated"])
combined = load_csvs(
    [
        "data/raw/char_features_animated.csv",
        "data/raw/char_features_live.csv",
    ]
)
scope = data.scope(media=["animated"], works=["Example title"])
ids = data.matching_characters(["Example trope"], scope=scope)
```

- `load_csv(path, medium=None)`과 `load_csvs(paths, media=None)`은 ALOHA 파일명에서 매체를 판별합니다. 기타 이름은 `unknown`으로 처리하거나 호출 시 매체를 지정할 수 있습니다. `load_csvs`의 `media`는 파일별 순서이며, 각 항목에 `None`을 사용하면 파일명 판별을 적용합니다.
- `load_aloha_zip(path, media=("animated", "live"))`은 정확한 파일명으로 선택한 멤버를 찾아 읽습니다. 하위 폴더를 허용하며, 같은 파일명에 해당하는 멤버가 둘 이상이거나 대상이 누락되면 실패합니다. 모든 로더의 `max_csv_bytes` 기본값은 CSV당 128 MiB이며 ZIP에서는 멤버의 압축 해제 크기를 검사합니다.
- 로더는 UTF-8과 UTF-8 BOM을 지원합니다. ID와 표기를 문자열 그대로 보존합니다. 필수 헤더, 공백만 있는 필드, 행 구조, ID별 이름·작품·매체 일관성을 검사합니다. 읽기 또는 검증 실패 시 `DataLoadError`를 발생시킵니다. 필수 헤더만 있는 CSV는 빈 데이터셋을 반환하고, 헤더가 없는 빈 파일은 오류입니다.
- `Dataset.characters`는 ID별 `Character(char_id, char_name, work, medium)`입니다. 읽기 전용 집합 인덱스는 `character_to_tropes`, `trope_to_characters`, `work_to_characters`, `medium_to_characters`에서 제공하며, `iter_mappings()`는 순서가 정해지지 않은 고유 `(char_id, trope)` 쌍을 순회합니다. 트로프가 한 개뿐인 캐릭터도 포함합니다.
- `report`는 원본 행·중복 제거 행·고유 매핑과 캐릭터·작품 표기·트로프 수를 제공합니다. `report.sources`에는 입력별 경로, 매체, 행 수, 중복 수가 기록됩니다. 같은 매핑이 여러 CSV에 나오면 최초 등장 이후의 행을 해당 입력의 중복으로 셉니다.
- `scope(media=None, works=None)`은 매체 내 합집합과 작품 내 합집합을 각각 구해 교차합니다. `None`은 해당 조건을 생략하며, 빈 선택은 결과를 비웁니다. 인덱스에 없는 선택값은 해당 캐릭터가 없는 것으로 처리합니다.
- `matching_characters(tropes, scope=None)`은 지정된 트로프를 모두 가진 ID의 집합을 반환합니다. 존재하지 않는 트로프가 하나라도 있거나 범위가 비어 있으면 결과는 빈 집합입니다. 트로프 조건이 비어 있으면 지정 범위에 속하는 전체 캐릭터가 결과입니다. 범위에 `None`을 주면 전체 데이터셋을 대상으로 조회합니다.

## 트로프 연관성

```python
from trope_atlas.analysis import analyze_association

scope = example.scope(works=["Clockwork Harbor"])
result = analyze_association(example, "Secret Identity", "Reluctant Hero", scope=scope)
```

- `AssociationResult`에는 트로프 이름, 범위 캐릭터 수, 개별 빈도, 동시 등장 수, 독립을 가정한 기대 횟수, Support, Lift 및 양방향 Confidence가 들어 있습니다.
- `scope=None`은 전체 데이터셋을 사용합니다. 명시적인 범위는 `Dataset.scope()`가 반환하는 것과 같은 캐릭터 ID의 `frozenset`입니다. 두 트로프를 모두 갖지 않은 캐릭터도 범위의 분모에 포함됩니다.
- 빈 범위에서는 건수가 모두 0이고 기대 횟수와 비율은 모두 `None`입니다. 범위가 비어 있지 않아도 Lift 또는 각 Confidence의 분모가 0이면 해당 지표는 `None`입니다.
- 두 트로프의 이름은 원본 표기와 정확히 일치해야 합니다. 동일한 트로프, 데이터셋에 없는 트로프 및 알 수 없는 범위 ID에는 `ValueError`가 발생합니다. 빈 데이터셋에서도 존재하지 않는 트로프에 같은 정책을 적용합니다.
