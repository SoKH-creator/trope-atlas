# Trope Atlas

캐릭터에 함께 등장하는 트로프의 관계와 반복되는 캐릭터 유형을 탐색하는 로컬 분석 도구입니다. 개인 연구를 오픈소스소프트웨어 과목 최종 프로젝트로 발전시키고 있습니다.

- 연구 시작일 — 2026-12-01
- 소프트웨어 개발 시작일 — 2026-12-03
- 과제 제출 기한 — 2026-12-06 23:59 (한국 시간)

시작 화면은 데이터 파일 없이 열립니다. 합성 예제와 로컬 ALOHA 데이터의 로딩 결과를 확인할 수 있습니다.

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

## 기술 스택

Python 3.12, Pandas, NumPy, SciPy, NetworkX, Plotly, Streamlit, Pytest, Ruff, GitHub Actions를 사용합니다.

## 데이터셋

분석에 사용할 데이터는 ALOHA 연구진의 `raw_data.zip`입니다. 대상 파일은 `char_features_animated.csv`와 `char_features_live.csv`이며, 열은 `feature`, `char_id`, `work`, `char_name`입니다. [연구진 공식 저장소](https://github.com/newpro/aloha-chatbot) · [연구진 배포 페이지](https://cs.uwaterloo.ca/~jhoey/research/aloha/)

데이터 이용 및 재배포 라이선스는 확인 중입니다. 원본, 추출 CSV, 전체 매핑, 전체 집계 결과는 로컬에만 보관합니다. `examples/`에는 직접 작성한 합성 CSV가 있습니다. CI는 ALOHA 데이터를 사용하지 않습니다.

시작 화면에서 **합성 예제** 또는 **로컬 ALOHA**를 고르고 **데이터 확인**을 누릅니다. 서로 다른 두 트로프를 선택하면 현재 분석 범위를 기준으로 빈도와 연관성 지표를 확인할 수 있습니다. 로컬 파일 배치와 Python API는 [데이터 사용 안내](data/README.md)를 참고하세요.

## v0.1.0 예정 범위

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
