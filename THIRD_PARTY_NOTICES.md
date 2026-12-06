# Trope Atlas 제3자 고지

## 자체 코드와 시연 데이터

Trope Atlas 자체 소스코드는 [MIT](LICENSE) 조건으로 제공됩니다.
가상 데이터 v1·v2와 `examples/`의 합성 CSV 3개는 프로젝트에서 작성했습니다. v1·v2 매니페스트의 CC0-1.0 표기는 기존 선언이며, 배포 시 적용 여부와 대상은 권리자의 최종 확인을 기다리고 있습니다. 합성 예제도 별도 승인 대상입니다. [CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/)

## Windows x64 실행 패키지

아래는 Python 3.12.16 및 `uv.lock`의 Windows 실행 의존성입니다.
휠의 라이선스 원문, 저작권 고지 및 NOTICE는 패키지의 `runtime/Lib/site-packages/` 아래 각 휠의 `*.dist-info`와 라이브러리 디렉터리에 보존됩니다.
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

- CPython 3.12.16의 PSF License Version 2, 역사적 라이선스와 일부 내장 구성 요소 고지는 `runtime/LICENSE.txt`에 있으며 Tk 고지는 `runtime/Tk-license.terms`에 있습니다. 런타임에서 확인된 구성에는 OpenSSL 3.5.10, SQLite 3.54.1, Python zlib 1.4 및 별도 zlib DLL 1.3.1, Expat 2.9.0, Tcl/Tk 8.6.15, libffi 8 ABI이 포함됩니다. [Python 라이선스](https://docs.python.org/3.12/license.html)
- Microsoft Visual C++ Distributable Code는 Python 런타임과 여러 휠에 있습니다. 해당 Microsoft 조건과 Python의 Windows 바이너리 고지가 적용됩니다. [Microsoft 재배포 조건](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)
- Streamlit 1.68.0 소스의 저작권 고지는 Copyright (c) Streamlit Inc. (2018–2022), Snowflake Inc. (2022–2026)입니다. 배포 휠에 별도 LICENSE 파일이 없어 [Apache License 2.0 원문](LICENSES/Apache-2.0.txt)을 동봉합니다. 배포 전 프런트엔드 번들의 추가 고지 범위를 확인할 예정입니다.
- NumPy·SciPy의 OpenBLAS/LAPACK 및 GCC 런타임 예외 고지는 각 휠 LICENSE에 있습니다. llvmlite는 LLVM 예외와 제3자 고지를, PyArrow는 Arrow C++ 라이브러리의 LICENSE 및 NOTICE를 제공합니다. Pillow의 이미지·폰트 라이브러리 고지와 Plotly의 브라우저 자산 고지도 해당 휠과 함께 제공됩니다. FreeType이 포함된 Pillow 배포의 고지는 “Portions of this software are copyright © The FreeType Project (www.freetype.org). All rights reserved.”입니다.

pytest·Ruff 및 그 개발 의존성과 빌드 도구 uv·Hatchling은 Windows 실행 패키지 구성에 포함되지 않습니다.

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
