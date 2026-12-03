from pathlib import Path

import streamlit as st

from trope_atlas.data import DataLoadError, load_aloha_zip, load_csv, load_csvs

_ROOT = Path(__file__).resolve().parents[3]


def render_home() -> None:
    st.set_page_config(page_title="Trope Atlas")
    st.title("Trope Atlas")
    st.write("캐릭터와 트로프의 관계를 탐색하는 로컬 분석 도구입니다.")
    source = st.radio("데이터 원본", ("합성 예제", "로컬 ALOHA"))
    if source == "로컬 ALOHA":
        st.caption("data/raw/에 raw_data.zip 또는 ALOHA 캐릭터 CSV를 두세요.")
    if not st.button("데이터 확인"):
        return
    try:
        if source == "합성 예제":
            dataset = load_csv(_ROOT / "examples" / "characters.csv")
        else:
            raw = _ROOT / "data" / "raw"
            archive = raw / "raw_data.zip"
            csv_paths = [
                path
                for name in ("char_features_animated.csv", "char_features_live.csv")
                if (path := raw / name).is_file()
            ]
            if archive.exists():
                dataset = load_aloha_zip(archive)
            elif csv_paths:
                dataset = load_csvs(csv_paths)
            else:
                raise DataLoadError("data/raw/에서 ALOHA 파일을 찾을 수 없습니다.")
    except (DataLoadError, OSError) as error:
        st.error(f"데이터 로딩 실패 — {error}")
        return

    report = dataset.report
    st.success(
        f"캐릭터 {report.character_count:,}개 · 작품 {report.work_count:,}개 · "
        f"트로프 {report.trope_count:,}개 · 고유 매핑 {report.mapping_count:,}개"
    )
    st.caption(f"원본 행 {report.raw_rows:,}개 · 중복 제거 {report.duplicate_rows:,}개")
