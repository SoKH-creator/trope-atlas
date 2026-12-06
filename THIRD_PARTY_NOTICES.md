# Trope Atlas 제3자 고지

## 자체 코드와 시연 데이터

Trope Atlas 자체 소스코드 및 데이터 생성기 코드는 MIT 조건으로 제공됩니다. [MIT 전문](LICENSE)

자체 제작 가상 데이터 v1·v2의 배포 파일과 아래 합성 CSV에는 CC0 1.0을 적용합니다. [CC0 1.0 전문](LICENSES/CC0-1.0.txt)

- `src/trope_atlas/data/demo_seed/` 및 `src/trope_atlas/data/demo_seed_v2/` 각각의 `animated.csv`, `live.csv`, `metadata.json`, `manifest.json`
- `examples/characters.csv`, `examples/demo_animated.csv`, `examples/demo_live.csv`

v2 생성용 별도 입력인 `scripts/demo_v2/design/`의 `name_pools.json`, `trope_catalog.json`, `work_titles.txt`, `generation_config.json`에도 CC0 1.0을 적용합니다. 생성기 Python 코드는 MIT입니다.

## Windows x64 자동 설치형 ZIP

공개 자동 설치형 ZIP의 구성은 자체 코드, 가상 데이터, 설치·실행 스크립트, 잠금 파일 및 문서입니다. uv, Python, 설치된 라이브러리, 휠 및 제3자 런타임 DLL은 사용자의 컴퓨터에서 공식 배포 출처를 통해 취득합니다.
휠의 라이선스 원문, 저작권 고지 및 NOTICE는 설치 폴더의 `.runtime/venv/Lib/site-packages/` 아래 각 휠의 `*.dist-info`와 라이브러리 디렉터리에 보존됩니다.
표의 라이선스는 패키지 수준 요약입니다. 네이티브 라이브러리와 프런트엔드 자산의 조건은 각 구성 요소 고지를 따릅니다.

| 구성 요소 | 버전 | 라이선스 | 의존 관계 |
| --- | --- | --- | --- |
| altair | 6.3.0 | BSD-3-Clause | 전이 |
| anyio | 4.16.0 | MIT | 전이 |
| attrs | 26.1.0 | MIT | 전이 |
| certifi | 2026.11.20 | MPL-2.0 | 전이 |
| charset-normalizer | 3.5.3 | MIT | 전이 |
| click | 8.5.1 | BSD-3-Clause | 전이 |
| cloudpickle | 3.1.3 | BSD-3-Clause | 전이 |
| colorama | 0.4.6 | BSD-3-Clause | 전이 |
| h11 | 0.16.0 | MIT | 전이 |
| idna | 3.20 | BSD-3-Clause | 전이 |
| itsdangerous | 2.2.0 | BSD-3-Clause | 전이 |
| Jinja2 | 3.1.6 | BSD-3-Clause | 전이 |
| joblib | 1.6.0 | BSD-3-Clause | 전이 |
| jsonschema | 4.26.0 | MIT | 전이 |
| jsonschema-specifications | 2025.9.1 | MIT | 전이 |
| llvmlite | 0.50.0 | BSD-2-Clause AND Apache-2.0 WITH LLVM-exception | 전이 |
| MarkupSafe | 3.0.4 | BSD-3-Clause | 전이 |
| narwhals | 2.30.0 | MIT | 전이 |
| networkx | 3.7 | BSD-3-Clause | 직접 |
| numba | 0.68.1 | BSD-2-Clause | 전이 |
| numpy | 2.5.5 | BSD-3-Clause 및 내장 구성 요소 고지 | 직접 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | 전이 |
| pandas | 3.1.2 | BSD-3-Clause | 직접 |
| pillow | 13.0.0 | MIT-CMU | 전이 |
| plotly | 7.2.0 | MIT | 직접 |
| protobuf | 7.36.2 | BSD-3-Clause | 전이 |
| pyarrow | 26.0.1 | Apache-2.0 | 전이 |
| pydeck | 0.9.3 | Apache-2.0 | 전이 |
| pynndescent | 0.8.0 | BSD-2-Clause | 전이 |
| python-dateutil | 4.0.0 | BSD-3-Clause | 전이 |
| python-multipart | 0.0.34 | Apache-2.0 | 전이 |
| referencing | 0.37.0 | MIT | 전이 |
| requests | 2.34.2 | Apache-2.0 | 전이 |
| rpds-py | 2026.9.1 | MIT | 전이 |
| scikit-learn | 1.9.1 | BSD-3-Clause | 직접 |
| scipy | 1.18.1 | BSD-3-Clause 및 내장 구성 요소 고지 | 직접 |
| starlette | 1.10.0 | BSD-3-Clause | 전이 |
| streamlit | 1.68.0 | Apache-2.0 | 직접 |
| threadpoolctl | 3.8.0 | BSD-3-Clause | 직접 |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | 전이 |
| typing_extensions | 4.16.0 | PSF-2.0 | 전이 |
| tzdata | 2026.6 | Apache-2.0 | 전이 |
| umap-learn | 0.5.12 | BSD-3-Clause | 직접 |
| urllib3 | 2.8.0 | MIT | 전이 |
| uvicorn | 0.55.0 | BSD-3-Clause | 전이 |
| watchdog | 7.1.1 | Apache-2.0 | 전이 |
| websockets | 17.4 | BSD-3-Clause | 전이 |

### 내장 구성 요소

- CPython 3.12.16의 PSF License Version 2와 역사적 조건, bzip2 및 Windows 런타임 고지는 설치된 CPython 디렉터리의 `LICENSE.txt`에 있습니다. OpenSSL 3.5.10은 OpenSSL Project Authors의 Apache-2.0 코드입니다. Expat 2.9.0, libffi 3.8.2, Tcl/Tk 8.6.15, liblzma 5.8.4, Python zlib 1.4 및 별도 zlib DLL 1.3.1의 고지는 `LICENSES/`와 설치된 CPython 디렉터리의 Tcl/Tk 고지에 있습니다. SQLite 3.54.1 코어는 퍼블릭 도메인으로 제공됩니다. [CPython 라이선스](https://docs.python.org/3.12/license.html) · [Python Build Standalone 소스와 릴리스](https://github.com/astral-sh/python-build-standalone/releases/tag/20261201) · [SQLite 권리 안내](https://sqlite.org/copyright.html)
- Microsoft Visual C++ CRT와 OpenMP DLL은 Microsoft 저작권 및 배포 조건의 적용을 받습니다. 독립 실행형으로 전환하는 경우 별도 재배포 근거를 추가로 확인해야 합니다. [Visual Studio 2022 재배포 목록](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution) · [Visual Studio 2026 재배포 목록](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution)
- NumPy의 OpenBLAS 0.3.34.237.2와 SciPy의 OpenBLAS 0.3.31.dev에는 LAPACK과 GCC 런타임이 포함됩니다. BSD 및 GCC Runtime Library Exception 3.1과 GPLv3 전문은 각 휠 LICENSE에 있습니다. 독립 실행형에 포함할 두 바이너리의 정확한 빌드 근거와 해당 소스 제공 범위는 확인 중입니다. [NumPy용 OpenBLAS 빌드 자료](https://pypi.org/project/scipy-openblas64/0.3.34.237.2/) · [GCC 예외 설명](https://www.gnu.org/licenses/gcc-exception-3.1-faq.html)
- Streamlit 1.68.0는 Streamlit Inc. (2018–2022)와 Snowflake Inc. (2022–2026)의 저작권 고지를 포함합니다. 해당 버전의 [Apache-2.0 전문](LICENSES/Apache-2.0.txt)을 동봉합니다. Plotly.py의 Plotly.js 4.1.1과 Streamlit 프런트엔드 잠금의 Plotly.js 4.3.0, deck.gl 9.4.1, KaTeX 고지 및 Plotly.py·PyDeck 번들의 MapLibre GL JS 6.9.0·5.14.0 고지는 `LICENSES/`에 있습니다. 기존 휠의 번들 내 고지와 Plotly labextension 고지도 보존합니다. 프런트엔드 전체의 전이 의존성 고지 대조는 확인 중입니다.
- Streamlit에 포함된 Adobe Source Code Variable 1.026, Source Sans 3 Variable 3.052, Source Serif 4 Variable 4.005의 SIL OFL 1.1과 저작권·예약 이름 고지는 각각 `LICENSES/Source-*.txt`에 있습니다. KaTeX 폰트는 Design Science, Inc. (2009–2010), Khan Academy (2014–2018)의 저작권 및 폰트별 Reserved Font Name을 파일 내에 보존합니다. [SIL OFL 1.1 전문](LICENSES/OFL-1.1.txt)
- Material Symbols Rounded 2.980 · Copyright 2026 Google LLC. All Rights Reserved. [Apache-2.0 전문](LICENSES/Apache-2.0.txt) · [Google Material Symbols 이용 조건](https://developers.google.com/fonts/docs/material_symbols)
- llvmlite 0.50.0, Numba, Pillow 및 PyArrow의 휠에 있는 LICENSE와 NOTICE를 보존합니다. Portions of this software are copyright © 1996–2002, 2006 The FreeType Project (https://freetype.org). All rights reserved. This software is based in part on the work of the Independent JPEG Group. [LLVM 22.1.0 업스트림 고지](LICENSES/LLVM-22.1.0.txt) · [libjpeg-turbo 3.2.0의 IJG 고지](LICENSES/libjpeg-turbo-3.2.0-README.ijg.txt)

### MPL 적용 파일과 소스

certifi 2026.11.20은 CA 번들 `certifi/cacert.pem`을 포함합니다. tqdm 4.70.1에는 `LICENCE`에 표시된 파일별 MPL 및 MIT 조건이 적용됩니다. 두 휠의 원래 파일과 고지를 보존합니다. 아래는 설치 버전에 대응하는 배포 소스이며, 소스 배포의 SHA-256은 `uv.lock`에도 기록돼 있습니다. [MPL 2.0 전문](LICENSES/MPL-2.0.txt)

- [certifi 2026.11.20 소스](https://files.pythonhosted.org/packages/51/33/4cd27639502f010084bcef7a2036391dd637439901341ce1a530f36f6e51/certifi-2026.11.20.tar.gz)
- [tqdm 4.70.1 소스](https://files.pythonhosted.org/packages/0d/ea/b2a5bd54b28a324dae8211928b2d730b6547500342c7e6c6dea08bd0a485/tqdm-4.70.1.tar.gz)

pytest·Ruff 및 개발 의존성과 Hatchling은 사용자 실행 환경에 설치되지 않습니다.

## 연구 및 데이터 출처

이 프로젝트의 배포 구성에는 아래 실제 데이터의 원본, 재가공 결과, 실제 데이터 기반 번역·메타데이터, 분석 결과 및 화면 캡처가 포함되지 않습니다. 사용자가 별도로 취득한 파일에는 각 출처의 조건이 적용됩니다.

| 출처 | 이용 조건과 확인 상태 |
| --- | --- |
| ALOHA | 연구 공개 및 인용 안내를 확인했습니다. 데이터 이용·재배포 범위는 미확인입니다. [공식 저장소](https://github.com/newpro/aloha-chatbot) · [배포 페이지](https://cs.uwaterloo.ca/~jhoey/research/aloha/) |
| Gala et al. TVTropes | 연구 다운로드 및 인용 안내를 확인했습니다. 원본과 원천 자료의 이용·재배포 범위는 미확인입니다. [공식 저장소](https://github.com/dhruvilgala/tvtropes) |
| TVTropes2IMDb | 데이터 카드의 매핑 라이선스 표기는 CC0-1.0입니다. 정확한 자료 버전과 원천 콘텐츠 권한은 별도 확인 대상입니다. [데이터 카드](https://huggingface.co/datasets/adorkin/tvtropes2imdb) |
| IMDb | 공식 비상업 데이터에는 개인·비상업적 이용 조건이 적용됩니다. [공식 안내](https://developer.imdb.com/non-commercial-datasets/) |
| Anime Offline Database | 출처는 ODbL 1.0 및 DbCL 1.0을 명시합니다. 이용 시 출처 표시와 해당되는 데이터베이스 공유 조건을 따릅니다. [공식 저장소](https://github.com/manami-project/anime-offline-database) |

- Li, A. W. et al. (2020). *ALOHA: Artificial Learning of Human Attributes for Dialogue Agents*. AAAI. [논문](https://ojs.aaai.org/index.php/AAAI/article/view/6328)
- Gala, D., Khursheed, M. O., Lerner, H., O’Connor, B., & Iyyer, M. (2020). *Analyzing Gender Bias within Narrative Tropes*. NLP+CSS, 212–217. [논문](https://aclanthology.org/2020.nlpcss-1.23/)
