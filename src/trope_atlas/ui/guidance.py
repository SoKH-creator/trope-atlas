"""Render the approved D8 interface copy using Streamlit's native elements."""

import re
from functools import cache
from pathlib import Path

import streamlit as st

_COPY = Path(__file__).with_name("copy")


@cache
def _copy(name: str) -> str:
    return (_COPY / f"{name}.md").read_text(encoding="utf-8").strip()


def _sections(name: str) -> tuple[str, list[tuple[str, str]]]:
    intro, *parts = re.split(r"^## (.+)\n", _copy(name), flags=re.MULTILINE)
    sections = [
        (title, body.strip().removesuffix("\n---").strip())
        for title, body in zip(parts[::2], parts[1::2], strict=True)
    ]
    return intro.strip().removesuffix("\n---").strip(), sections


def _with_links(body: str) -> str:
    return re.sub(r"https://[^\s]+", r"<\g<0>>", body)


def render_home_intro() -> None:
    with st.container(key="ta_home_intro"):
        st.markdown(_copy("HOME"))


def render_project_intro() -> None:
    st.markdown(_with_links(_copy("PROJECT_INTRO")))


def render_guide() -> None:
    intro, sections = _sections("ANALYSIS_GUIDE")
    (title, scenarios), *details, (sequence_title, sequence) = [
        (title.split(". ", 1)[1], body) for title, body in sections
    ]
    with st.container(key="ta_guide"):
        st.markdown(intro)
        st.subheader(title)
        rows = [line.strip("|").split("|") for line in scenarios.splitlines()[2:]]
        with st.container(key="ta_guide_cards"):
            for question, recommendation in rows:
                with st.container(border=True):
                    st.markdown(f"**{question.strip()}**")
                    st.markdown(recommendation.strip())
        st.subheader(sequence_title)
        st.markdown(sequence)
        for heading, group in (
            ("기능별 사용법", details[:7]),
            ("분석 결과 이해하기", details[7:]),
        ):
            st.subheader(heading)
            for section, body in group:
                with st.expander(section):
                    st.markdown(body)


def render_data_intro() -> None:
    intro, _ = _sections("DATA_SELECTION")
    title, body = intro.split("\n\n", 1)
    st.title(title.removeprefix("# "))
    st.markdown(body)


def render_data_guidance() -> None:
    _, sections = _sections("DATA_SELECTION")
    st.subheader("데이터 선택 안내")
    for title, body in sections:
        with st.expander(title):
            st.markdown(_with_links(body))
