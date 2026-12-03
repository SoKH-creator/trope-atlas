import streamlit as st


def render_home() -> None:
    st.set_page_config(page_title="Trope Atlas")
    st.title("Trope Atlas")
    st.write("캐릭터와 트로프의 관계를 탐색하는 로컬 분석 도구입니다.")
    st.info(
        "초기 개발 환경입니다. 데이터 탐색과 분석 기능은 v0.1.0에서 추가할 예정입니다."
    )
