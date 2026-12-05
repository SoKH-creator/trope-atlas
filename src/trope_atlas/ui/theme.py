"""Slate Blue roles that Streamlit does not expose as independent slots."""

import streamlit as st

ON_PRIMARY = {"light": "#FFFFFF", "dark": "#14233B"}
GRAPH_SECONDARY = {"light": "#93ACCF", "dark": "#6083B3"}
MEDIA_COLORS = {"animated": "#4477AA", "live": "#CC8844", "unknown": "#88919E"}


# st.container(key=...) exposes st-key-* CSS classes as a public API.
_STYLES = """
<style>
.st-key-ta_portal {max-width: 73rem; margin-inline: auto}
.st-key-ta_portal [class*="st-key-ta_top_"] button {border-color: transparent}
.st-key-ta_hero {padding: 1.25rem 0 0.2rem}
.ta-hero-text {text-align: center}
.ta-hero-text h1 {padding: 0; line-height: 1.2; margin: 0 0 .55rem;
  font-size: clamp(1.9rem, 4vw, 3rem); letter-spacing: -.045em}
.ta-hero-text p {margin: 0 0 1rem}
.st-key-ta_metrics {text-align: center; padding-block: .3rem .7rem}
[class*="st-key-ta_card_"] {min-height: 6rem}
[class*="st-key-ta_card_"] button {text-align: left; justify-content: flex-start;
  font-weight: 650; border-color: transparent}
[class*="st-key-ta_card_"] p {margin-bottom: 0}
.st-key-ta_menu button {justify-content: flex-start; text-align: left}
[class*="st-key-ta_nav_"] button {border-color: transparent}
.st-key-ta_conditions, .st-key-ta_inspector, .st-key-ta_results,
.st-key-ta_search_preview, .st-key-ta_detail_summary {
  background: var(--st-secondary-background-color, transparent)
}
.st-key-ta_detail_summary h2 {padding-top: 0}
@media (max-width: 640px) {
  .st-key-ta_hero {padding-top: .65rem}
  [class*="st-key-ta_card_"] {min-height: auto}
}
</style>
"""


def render_styles() -> None:
    st.html(_STYLES)
