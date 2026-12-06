"""Labels for existing analysis widgets within the active, validated dataset."""

import streamlit as st

from trope_atlas.data.model import Character, Dataset, WorkKey


def _catalog(dataset: Dataset, kind: str) -> dict:
    bundle = st.session_state.get("dg_catalog")
    return bundle[2][kind] if bundle and bundle[0] is dataset else {}


def trope_label(dataset: Dataset, key: str) -> str:
    catalog = _catalog(dataset, "trope")
    if catalog:
        entry = catalog.get(dataset.stable_trope_id(key))
        if entry and entry.korean:
            return entry.label
    return dataset.trope_display_label(key)


def work_label(dataset: Dataset, key: WorkKey) -> str:
    entry = _catalog(dataset, "work").get(key)
    return entry.label if entry else dataset.work_titles[key]


def character_label(dataset: Dataset, character: Character) -> str:
    entry = _catalog(dataset, "character").get(character.internal_id)
    return entry.label if entry else character.char_name
