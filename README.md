# Trope Atlas

캐릭터에 함께 등장하는 트로프의 관계와 반복되는 캐릭터 유형을 탐색하는 로컬 분석 도구입니다. 개인 연구를 오픈소스소프트웨어 과목 최종 프로젝트로 발전시키고 있습니다.

- 연구 시작일 — 2026-12-01
- 소프트웨어 개발 시작일 — 2026-12-03
- 과제 제출 기한 — 2026-12-06 23:59 (한국 시간)

합성 예제로 바로 시작할 수 있습니다. 캐릭터·작품·트로프를 검색하고, 함께 등장하는 트로프의 연관성과 근거 캐릭터를 확인한 뒤 매체와 작품별 차이를 비교합니다.

제출 버전은 전체 캐릭터 지도와 유사 캐릭터 탐색을 제공합니다. 시대별 탐색과 X/Y 캐릭터 특성 비교는 향후 확장 기능입니다.

## 설치 및 실행

Python 3.12와 [uv](https://docs.astral.sh/uv/)를 사용할 수 있는 환경에서 저장소 루트에서 실행합니다. `uv sync`가 `.venv` 가상환경을 생성하고 `uv.lock`에 기록된 버전을 설치합니다.

```sh
uv sync --locked
uv run --no-sync streamlit run app.py
```

브라우저에서 `http://127.0.0.1:8501`을 엽니다. 사용 통계 수집은 비활성화되어 있습니다. API 키나 사용자 계정 없이 실행할 수 있습니다.

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
```

## 기본 시연

**소금유리 연대기 시연 → 데이터 확인**을 누르세요. 설치에 포함된 시연 자료에는
가상 캐릭터 1,200명, 작품 120개, 트로프 100개, 매핑 12,000개가 있습니다.
애니메이션과 실사는 각 600명입니다. 가상 공개 연도가 있는 각 시대에는 220명씩,
연도 미확인 작품에는 100명이 속합니다. 작품 연도는 작품 단위의 가상 설정입니다.

- **통합 검색**에서 `Irulen` 또는 시연 한국어 이름을 검색하세요. 결과의 이름 버튼은 상세를 열고, 트로프의 **+ 선택**은 분석용 조합만 편집합니다. **뒤로**로 검색어와 페이지를 복원할 수 있습니다.
- **연관성 분석**에서 `Silver Wake`와 `Ochre Flag`를 고르고 **조건 적용**을 누르면 동시 등장 120건, 기대 등장 수 120건, 연관성(lift) 1이 나옵니다.
- `Justice Compass`와 `Own Verdict`를 비교하고 **조합 확장**에서 `Authority Doubt`를 골라 **확장 조합 적용**을 누르세요. **근거 캐릭터 보기**에서 결과를 확인할 수 있습니다.
- `Cinder Key`로 희귀 사례를, `Harbor Pact`로 작품 편중 사례를 확인하세요. 작품 상세에는 알려진 가상 공개 연도가 표시됩니다.
- 데이터 선택을 저장하면 다음 방문에 **준비된 데이터로 시작**을 사용할 수 있습니다. 앱 오른쪽 위의 **Theme** 메뉴에서 시스템·라이트·다크 테마를 고를 수 있습니다.

데이터는 `python scripts/generate_demo.py`로 재현할 수 있습니다. 생성기 v1, seed
120051입니다. `demo_seed/manifest.json`에 해시와 출처를 기록했습니다. 독자 생성한
시연 데이터에는 CC0-1.0을 적용합니다. 가상 한국어/영어 명칭과 가상 연도는
`fictional_metadata()`에서 읽을 수 있습니다. 작품은 `(medium, title_en)`,
캐릭터는 `char_id`, 트로프는 `name_en`을 같은 출처의 원문 키와 연결합니다.
작품 연도 미확인은 JSON의 `null`로 보존됩니다. 모든 분포와 연관성은 시연을
위해 설계한 가상 예시입니다.

SQLite에서도 확인하려면 전용 새 데이터 디렉터리에 시연 CSV를 가져오세요.

```sh
uv run --no-sync python -m trope_atlas.data --data-dir "<absolute-demo-dir>" ingest-demo
uv run --no-sync python -m trope_atlas.data --data-dir "<absolute-demo-dir>" summary
```

## 소규모 합성 예제로 따라 하기

**매체 비교 합성 예제 → 데이터 확인**을 누르세요. 직접 작성한 캐릭터 6명(애니메이션 3명, 실사 3명)이 로드됩니다. 같은 이름의 작품 `Glass Harbor`가 두 매체에 한 번씩 등장합니다. **합성 예제**는 파일 형식을 보여 주는 매체 미상 캐릭터 2명의 별도 예시입니다.

1. **통합 검색**에서 `Mira`를 입력하고 캐릭터 상세를 여세요. 개요에 기록된 트로프 세 개가 표시됩니다.
2. **연관성 분석**에서 A에 `Secret Identity`, B에 `Signal Keeper`를 선택하고 **조건 적용**을 누르세요. 전체 6명 중 각각 3명과 3명, 둘 다 가진 캐릭터는 2명입니다. 등장 비율은 2/6, 기대 등장 수는 1.5, 연관성(lift)은 약 1.33입니다.
3. **조합 확장**에서 `Lost Map`을 골라 **후보 추가**를 누르세요. **근거 캐릭터 보기**에서 세 트로프를 모두 가진 Mira 한 명을 확인할 수 있습니다.
4. **캐릭터 유형 발견 → 빈발 조합 탐색**에서 조합 목록과 관계망을 확인하세요. 관계를 선택하고 **연관성 분석에 적용**을 누르면 전달할 조건을 미리 확인하거나 취소할 수 있습니다.
5. 원래 쌍의 **매체·작품 집합 비교**를 열고 작품 집합에 `애니메이션 · Glass Harbor`와 `실사 · Glass Harbor`를 각각 고르세요. 분모는 2명과 1명입니다.
6. **분석 필터**에서 **애니메이션**을 고르고 **조건 적용**을 누르면 분모가 3명으로 줄어듭니다. 최소 동시 등장 수를 3으로 올려도 분모는 3명입니다. **분석 필터 초기화 → 조건 적용**으로 전체 범위에 돌아갑니다.

## 지표 읽기

| 지표 | 분모와 의미 |
| --- | --- |
| N, n(A), n(B), n(A,B) | 선택 범위의 고유 캐릭터 수, A·B 각각을 가진 수, 둘을 함께 가진 수 |
| 등장 비율 (Support) | n(A,B) / N. 범위의 캐릭터 중 두 트로프가 함께 등장한 비율 |
| 기대 등장 수 | n(A) × n(B) / N. 현재 주변 빈도에서 독립을 가정한 횟수 |
| 연관성 (Lift) | 관측 횟수 / 기대 횟수. 1보다 크면 기대보다 자주 등장하며 상한이 1인 지표가 아닙니다. |
| 조건부 등장 비율 (Confidence) | A → B는 n(A,B) / n(A), B → A는 n(A,B) / n(B) |
| 최다 작품 비중 | 가장 많은 공동 출현 캐릭터를 보유한 작품의 근거 캐릭터 수 / n(A,B). 비교 표에서는 매체와 내부 작품 ID 조합이 작품 단위입니다. |

분모가 0인 지표는 정의되지 않습니다. 두 주변 빈도가 양수이고 공동 출현이 없으면 Lift는 0입니다. 작은 표본이나 한 작품에 몰린 근거는 큰 Lift를 만들 수 있습니다. 매체별 표본 구성과 태그 밀도도 다를 수 있으므로 N, 주변 빈도, 작품별 근거 수를 함께 보세요. 이 분석은 인과관계나 통계적 유의성을 검정하지 않습니다.

## 기술 스택

Python 3.12, Pandas, NumPy, SciPy, NetworkX, Plotly, Streamlit, Pytest, Ruff, GitHub Actions를 사용합니다.

## 데이터셋

외부 연구 자료인 ALOHA는 연구진 배포 페이지에서 별도로 안내하는 `raw_data.zip` 자료입니다. 대상 파일은 `char_features_animated.csv`와 `char_features_live.csv`이며, 열은 `feature`, `char_id`, `work`, `char_name`입니다. [연구진 공식 저장소](https://github.com/newpro/aloha-chatbot) · [연구진 배포 페이지](https://cs.uwaterloo.ca/~jhoey/research/aloha/)

데이터 이용 및 재배포 라이선스는 확인 중입니다. 원본, 추출 CSV, 전체 매핑, 전체 집계 결과는 로컬에만 보관합니다. `examples/`에는 직접 작성한 합성 CSV가 있습니다. CI는 ALOHA 데이터를 사용하지 않습니다.

외부 ALOHA/Gala 전용 입력과 실제 외부 메타데이터 적용은 보류 상태입니다.
일반 CSV는 **로컬 SQLite → 내 CSV 등록 또는 철회**에서 절대 경로와
`user:my-source`처럼 고정된 출처 식별자를 입력해 가져옵니다.
로컬 이용을 명시적으로 확인하면 파일을 읽고 해시를 등록합니다.
권리 상태는 미확인으로 유지되며 로컬 읽기·변환·분석만 확인됩니다.
번역·공개·상업적 이용 허가는 별도로 확인해야 합니다.

```sh
uv run --no-sync python -m trope_atlas.data register "<absolute-csv-path>" --source user:my-source --confirm-local-use
uv run --no-sync python -m trope_atlas.data ingest "<absolute-csv-path>" --media animated
uv run --no-sync python -m trope_atlas.data summary
uv run --no-sync python -m trope_atlas.data revoke user:my-source
```

같은 경로의 내용이 바뀌면 동일한 출처 식별자로 다시 등록하고 가져오세요.
철회하거나 내용이 바뀌면 기존 스냅샷과 캐시의 결과 표시가 중단됩니다.
로컬 등록 DB `local-confirmations.sqlite3`에는 경로, 확인 시각, 정책 버전,
해시가 저장됩니다. 스냅샷은 파일명과 경로 해시를 포함하는 확인 기록에
결속되므로 등록 DB와 원본을 함께 관리하세요. 이전 정책의 승인·합성 스토어는
기존 승인 manifest와 seal로 읽으며 캐시 지문만 정책 버전 2에 맞춰 바뀝니다.
HMAC는 데이터 무결성을 검사하며 권리 상태는 출처와 등록 정책으로 판정합니다.

### 로컬 SQLite 저장소

저장소 루트에서 다음 명령으로 등록된 합성 CSV를 수입하고 요약을 확인합니다.

```sh
uv run --no-sync python -m trope_atlas.data ingest examples/demo_animated.csv examples/demo_live.csv --media animated live
uv run --no-sync python -m trope_atlas.data summary
```

앱에서 **로컬 SQLite → 데이터 확인**을 선택하면 현재 활성 스냅샷을 읽습니다.
SQLite 대시보드는 WorkKey와 내부 트로프 ID를 사용합니다. 기존 CSV API의
작품·트로프 표기 수와 문자열 필터는 유지됩니다. 출처가 같은 CSV들은 한 번에
지정하세요. 성공한 수입은 해당 출처의 활성 스냅샷을 교체하며 다른 출처는
유지합니다. 실패하면 이전 스냅샷과 매핑이 유지됩니다.

데이터 루트는 CLI의 `--data-dir` 또는 Python의 명시 경로, 환경 변수
`TROPE_ATLAS_DATA_DIR`, 저장소의 `data/` 순으로 결정됩니다. 앱은 환경 변수
또는 기본 경로를 사용합니다. 원본은 사용자 관리 영역의 `raw/`에 보관하고,
`store/trope_atlas.sqlite3`와 무결성 검증에 쓰는 `store/.store-key`는
같은 로컬 저장소에 보관합니다. 앱 사용자가 관리하는 이 키는 로컬 신뢰
경계의 일부입니다. 저장소와 키를 Git이나 배포 ZIP에 포함하지 마세요.
`store/analysis-cache.sqlite3`에는 앱이 다시 계산할 수 있는 요약, 연관성,
트로프 쌍, 선택 조합 확장 결과와 네트워크 좌표를 저장합니다. 좌표에는
노드별 위치만 기록하며 관계 통계는 쌍 결과에서 가져옵니다. 매니페스트는
코드 및 결과 형식 버전, 정규화된 매개변수, 현재 데이터와 권한의 지문을
기록합니다. 앱은 권한과 무결성을 확인한 뒤 인증된 UTF-8 JSON을 조회합니다.
항목이 없거나 읽을 수 없으면 승인된 활성 데이터로 다시 계산합니다.

앱 소유 캐시의 항목은 다음 명령으로 초기화할 수 있습니다. 이 명령은 등록된
저장소 키로 캐시 소유권을 확인한 뒤 캐시 트랜잭션만 실행합니다.

```sh
uv run --no-sync python -m trope_atlas.data --data-dir "<absolute-data-dir>" clear-cache
```

일반 화면 조작에서는 검증된 SQLite 스냅샷을 재사용합니다. 최초 로딩,
수입·메타데이터 쓰기, 파일 변경 감지 및 수동 검증에서 전체 seal을 확인합니다.
읽을 때 현재 이용 확인과 철회 상태를 검사합니다. 실패한 스냅샷의 기존 결과는
표시하지 않습니다. 이 검사 정책은 우발적 변경·손상을 감지하며, 파일 상태
감지를 의도적으로 회피하는 로컬 변조에는 완전한 방어를 보장하지 않습니다.

```sh
uv run --no-sync python -m trope_atlas.data --data-dir "<absolute-data-dir>" verify
```

권한 철회, 지원하지 않는 스키마 또는 원본 저장소 무결성 실패 시 기존
DB와 원본을 보존하세요. 기존 저장소 복구에는 권한과 무결성이 확인된
자료와 사용자의 명시적 작업이 필요합니다. 합성 자료로 계속 작업하려면
새로운 빈 절대 경로를 지정해 별도 저장소를 만들 수 있습니다.

```sh
uv run --no-sync python -m trope_atlas.data --data-dir "<new-absolute-data-dir>" ingest examples/demo_animated.csv examples/demo_live.csv --media animated live
```

앱을 새 경로에 연결하려면 실행 전에 `TROPE_ATLAS_DATA_DIR`를 설정하세요.
캐시 파일 자체가 손상되어 소유권을 확인할 수 없으면 캐시 없이 분석합니다.
파일을 관리자가 별도로 확인하고 보관한 뒤 앱을 재실행하면 새 캐시를 만들 수 있습니다.

합성 데이터의 검증·쌍 캐시 비용은 저장소 루트에서
`uv run --no-sync python scripts/profile_d1_cache.py`로 재현할 수 있습니다.

CSV에는 파일당 128 MiB, ZIP에는 압축 파일 전체에 512 MiB, 선택한 CSV
압축 해제 크기에는 파일당 128 MiB의 기본 한도가 적용됩니다.

## v0.1.0 핵심 기능

- F01–F03 데이터 불러오기·전처리, 데이터셋 대시보드, 캐릭터·작품·트로프 검색
- F04–F06 트로프 연관성 분석, 연관 트로프 확장, 빈발 트로프 조합
- F07–F10 트로프 관계 시각화, 근거 캐릭터 탐색, 범위·조건 필터, 매체·작품별 비교

[개발 흐름](docs/contributing.md)을 참고하세요.

## 라이선스

이 프로젝트에서 작성한 소프트웨어에 [MIT 라이선스](LICENSE)를 적용합니다. ALOHA 데이터는 해당 라이선스의 적용 범위 밖입니다.

## 분석 필터 API

F04의 연관성 화면은 매체와 작품을 바꿀 때마다 분석 범위를 다시 계산합니다.
전체 매체에는 Unknown 캐릭터도 포함되며, Unknown 캐릭터가 있으면 해당 매체를
별도로 선택할 수 있습니다. 선택한 작품은 OR, 매체와 작품 사이에는 AND를 적용합니다.
작품을 선택하지 않으면 해당 매체의 모든 작품이 분석 대상입니다.
작품명은 F01의 정확한 작품 키를 사용하며, 표기가 같은 작품은 하나의 선택 항목으로
표시합니다. 캐릭터는 고유 ID로 집계합니다.

```python
from trope_atlas.analysis import AnalysisFilters, analyze_association, available_works

works = available_works(dataset, "animated")
filters = AnalysisFilters(medium="animated", works=works[:2], min_cooccurrence=2)
scope = filters.scope(dataset)
result = analyze_association(dataset, trope_a, trope_b, scope=scope)
qualifies = filters.meets_minimum(result.cooccurrence_count)
```

- F05와 F06은 동일한 `scope`에서 통계를 계산한 뒤, 결과 목록에
  `meets_minimum(count)`를 적용할 수 있습니다. F04는 기준 미충족 안내와 지표를 함께 표시합니다.
- F08은 `dataset.matching_characters(tropes, scope=scope)`로 집계의 근거 ID를 조회할 수 있습니다.
- F10은 비교군마다 `AnalysisFilters`를 만들고 각 범위에서 지표를 계산할 수 있습니다.
  `None`은 전체 범위, 빈 `frozenset`은 캐릭터가 없는 범위입니다.
- Streamlit 화면은 `trope_atlas.ui.analysis_filters.render_analysis_filters(dataset)`를
  한 번 호출해 공통 필터를 사용하고, 데이터 교체 시 `reset_analysis_filters()`를 호출합니다.


### SQLite 현지화와 외부 연결 검수

기존 승인 SQLite 저장소는 읽거나 수입할 때 v1의 원본 권한과 seal을 확인한 뒤 v2로 자동 이관합니다. 이관에는 저장소 쓰기 권한이 필요합니다.

- `SQLiteStore.metadata`에서 `propose_label`, `propose_metadata`, `propose_identifier`로 초기 기록을 작성합니다. 메타데이터와 각 근거 출처에 별도 애플리케이션 권한 등록이 필요합니다.
- `review_subject`로 대상과 주장에 연결된 근거를 만들고 `review`에 근거 ID와 검수자를 전달합니다. 공식 표시명에는 해당 판본의 공식 명칭 근거가 필요합니다. 외부 ID와 작품 연도에는 동일 판본의 직접 근거가 필요합니다.
- `withdraw_review`는 이전 승인을 취소하고 근거를 보존합니다.
- `search_page`는 원문과 검수된 이름을 검색해 안정 ID, 일치 명칭과 출처를 반환합니다. `verified_start_year`와 `verified_identifiers`는 충돌과 권한 상태를 검사합니다. `digests`는 현재 메타데이터와 메타데이터 권한의 SHA-256을 순서대로 반환합니다.
- `SourceAdapter`는 합성 fixture로 검증한 typed observation 계약입니다. 정확 일치, 정규화 후보와 충돌을 구분합니다. Gala 정의 연결은 참조 후보로 유지합니다.


### 가상 시연 데이터

GUI의 기본 데이터는 **Trope Atlas 가상 캐릭터 시연**(v2)입니다. 이전에 저장한 소금유리 연대기 시연(v1)은 시작 확인 후 다시 열 수 있습니다. SQLite CLI의 `ingest-demo`는 v1이 기본이며 `ingest-demo --demo-version 2`로 v2를 지정합니다.

v2 출처는 `synthetic:trope-atlas-demo-v2`, 버전 2, seed 120052이며 데이터에는 CC0-1.0이 선언되어 있습니다. 코드에는 MIT 라이선스가 적용됩니다.

Trope Atlas의 탐색·분석 기능을 설명하고 검증하기 위해 특정 패턴을 의도적으로 설계한 가상 데이터입니다. 실제 작품·캐릭터에 대한 연구 자료나 현실의 문화적 추세를 재현한 자료가 아닙니다. 등장 빈도, 유형 조합, 매체 차이 및 시대별 변화는 기능 시연 목적에 맞춰 구성했습니다. 발견되는 조합을 실제 창작 경향이나 인과관계의 근거로 해석할 수 없습니다. 명칭은 독자 작성했으며 실존 대상과 우연히 일치할 수 있습니다.
