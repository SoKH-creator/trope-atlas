"""Shared layout and roles beyond Streamlit's native theme slots."""

from urllib.parse import quote

import streamlit as st

PRIMARY = {"light": "#667342", "dark": "#B9CE89"}
ON_PRIMARY = {"light": "#FFFFFF", "dark": "#273211"}
SELECTION_OUTLINE = {"light": "#B96930", "dark": "#E5A266"}
GRAPH_SECONDARY = {"light": "#A6B385", "dark": "#8EA565"}
EVOLUTION_CANDIDATE = {"light": "#657D36", "dark": "#C3D799"}
EVOLUTION_PERSISTENCE = {"light": "#287D65", "dark": "#84C6AA"}
EVOLUTION_CHANGE = {"light": "#B46125", "dark": "#F1AC6C"}
MEDIA_COLORS = {"animated": "#4477AA", "live": "#CC8844", "unknown": "#88919E"}
LIFT_COLORS = {"below": "#4477AA", "independent": "#B9B9B9", "above": "#CC6677"}

_ICON_PATHS = {
    "home": "M3 11 12 3l9 8v10h-6v-6H9v6H3z",
    "search": "M15 15l5 5M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z",
    "person": "M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
    "movie": "M3 4h18v16H3zM7 4v16m10-16v16M3 9h4m-4 6h4m10-6h4m-4 6h4",
    "diamond": "m3 9 4-5h10l4 5-9 12zM3 9h18M9 9l3 12 3-12",
    "query_stats": "M3 4v16h18M6 15l5-5 4 2 5-6",
    "hub": "M12 8v8M8 11l8 6M16 11l-8 6M12 3a3 3 0 1 1 0 6 3 3 0 0 1 0-6ZM5 16a3 3 0 1 1 0 6 3 3 0 0 1 0-6Zm14 0a3 3 0 1 1 0 6 3 3 0 0 1 0-6Z",
    "scatter_plot": "M3 3v18h18M8 16h.1M12 11h.1M16 13h.1M19 6h.1",
    "timeline": "M3 17l5-6 5 2 7-7M4 21h16",
    "database": "M4 6v12c0 2 4 3 8 3s8-1 8-3V6M4 12c0 2 4 3 8 3s8-1 8-3M20 6c0 2-4 3-8 3S4 8 4 6s4-3 8-3 8 1 8 3Z",
    "description": "M5 3h10l4 4v14H5zM8 10h8m-8 4h8m-8 4h6",
    "info": "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18ZM12 11v6m0-10h.01",
    "settings": "m10 3-1 3-3 1-3 3 2 2-1 4 3 3 3-1 2 3 4-2 1-3 4-1v-4l-3-2-1-4-4-1-2 2zM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
}


def _icon_styles() -> str:
    styles = []
    for name, path in _ICON_PATHS.items():
        svg = quote(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
        styles.append(
            f'.st-key-ta_icon_{name}, .st-key-ta_card_{name}{{--ta-icon:url("data:image/svg+xml,{svg}")}}'
        )
    return "<style>" + "".join(styles) + "</style>"


_STYLES = """
<style>
[data-testid="stElementContainer"]:has(.ta-layout-marker) {display:none}
[data-testid="stApp"] {
  --ta-on-primary: light-dark(#FFFFFF, #273211);
  --ta-selection: light-dark(#E8ECD9, #3A482B);
  --ta-muted: light-dark(#6F765F, #B0BE9D);
  --ta-selection-outline: light-dark(__TA_SELECTION_OUTLINE_LIGHT__, __TA_SELECTION_OUTLINE_DARK__);
  --ta-nav-heading: light-dark(#DCE1CE, #B0BE9D);
  --ta-text: light-dark(#363C2D, #E8EEDC);
  --ta-surface: light-dark(#FFFFFC, #292F22);
  --ta-primary: light-dark(#667342, #B9CE89);
  --ta-border: light-dark(#DCE1CE, #48553A);
}
[data-testid="stMainBlockContainer"] {
  width: calc(100% - 64px); max-width: 960px; padding: 32px 0 48px;
  container-type: inline-size;
}
[data-testid="stMainBlockContainer"]:has(.ta-width-1040) {max-width: 1040px}
[data-testid="stMainBlockContainer"]:has(.ta-width-1200) {max-width: 1200px}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap:24px}
[data-testid="stHeader"] [data-testid="stAppDeployButton"] {display:none}
[data-testid="stHeader"] {background: transparent; pointer-events: none}
[data-testid="stHeader"] button, [data-testid="stHeader"] [role="button"] {pointer-events:auto}
[data-testid="stMainBlockContainer"] h2 {font-size:28px}
[data-testid="stMainBlockContainer"] h3 {font-size:20px}
[data-testid="stMainBlockContainer"] p, [data-testid="stSidebar"] p {font-size: 15px; line-height:1.5}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {opacity:1}
[data-testid="stCaptionContainer"] p {font-size:13px; color:var(--ta-muted)}
[data-testid="stSidebar"] {width:224px!important; min-width:224px!important}
[data-testid="stSidebar"][data-collapsed="true"] {min-width:0!important; width:0!important}
[data-testid="stSidebarContent"] {padding-inline:0!important}
[data-testid="stSidebarContent"] > div:has(.st-key-ta_menu) {padding:24px 6px 24px!important}
[data-testid="stSidebarUserContent"] {padding-inline:16px!important}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] .st-key-ta_menu {width:100%}
[data-testid="stSidebarUserContent"] > div {padding-inline:0!important}
[data-testid="stSidebarHeader"] {padding-inline:16px!important}
.st-key-ta_menu, .st-key-ta_menu > div, .st-key-ta_menu [data-testid="stVerticalBlock"] {gap:0}
:is([class*="st-key-ta_icon_"],[class*="st-key-ta_card_"]) button::before {
  content:""; flex:0 0 16px; height:16px; background:currentColor;
  mask:var(--ta-icon) center / contain no-repeat;
}
[class*="st-key-ta_card_"] button::before {flex-basis:24px;height:24px}
.st-key-ta_menu h2 {margin-bottom:8px}
 .st-key-ta_menu .stButton button[data-testid] {height:36px; min-height:36px; justify-content:flex-start; border:0; background:transparent; gap:10px}
.st-key-ta_menu button p {font-size:14px; white-space:nowrap}
.st-key-ta_menu button > div, [class*="st-key-ta_card_"] button > div {justify-content:flex-start}
.st-key-ta_menu button > div p {text-align:left}
.st-key-ta_menu button span[data-testid="stIconMaterial"] {font-size:16px}
.st-key-ta_menu .stButton button[data-testid][kind="primary"] {background:var(--ta-primary); color:var(--ta-on-primary)}
.st-key-ta_menu .stButton button:hover {background:var(--ta-selection); color:var(--ta-text)}
.ta-nav-heading {margin:20px 0 4px; color:var(--ta-nav-heading); font-size:12px; font-weight:600}
button[data-testid^="stBaseButton-"] {min-height:36px; border-radius:6px; box-shadow:none}
button[data-testid^="stBaseButton-"]:hover {background:var(--ta-selection); color:var(--ta-text)}
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  min-height:40px; background:var(--ta-primary); color:var(--ta-on-primary);
}
[data-testid="stTextInputRootElement"], [data-testid="stSelectbox"] [role="combobox"], [data-testid="stMultiSelect"] [data-baseweb="select"] > div:first-child {
  min-height:40px; border-radius:6px; background:var(--ta-surface);
}
[data-baseweb="tag"] {background:var(--ta-selection); color:var(--ta-text)}
[role="tab"] {min-height:40px; padding-inline:16px}
.st-key-dg_kind button, .st-key-dg_discovery_mode button {min-height:40px;border-radius:6px}
.st-key-dg_discovery_mode button {min-height:44px}
:is(.st-key-dg_kind,.st-key-dg_discovery_mode) button[aria-checked="true"],
[role="tab"][aria-selected="true"] {background:var(--ta-selection)!important; color:var(--ta-text)!important}
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] details {box-shadow:none}
[data-testid="stVerticalBlock"][overflow] {box-shadow:none}
:is(.st-key-ta_conditions,.st-key-ta_conditions_association,.st-key-ta_detail_summary,[class*="st-key-ta_metric_"],[class*="st-key-ta_inspector"],[class*="st-key-ta_preview_controls_"]) {padding:20px}
.st-key-ta_enlarged_chart {min-height:75vh}
[data-testid="stDialog"]:has(.st-key-ta_enlarged_chart) [role="dialog"] {width:min(94vw,1600px);max-width:none}
[data-testid="stForm"]:has(.st-key-dg_search) {max-width:720px}
.st-key-ta_search_box {max-width:720px}
.st-key-ta_guide_cards > [data-testid="stVerticalBlock"] {
  display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
}
.st-key-ta_guide [data-testid="stMarkdownContainer"] table {max-width:100%}
.st-key-ta_guide [data-testid="stMarkdownContainer"] :is(th,td) {
  white-space:normal;
  overflow-wrap:anywhere;
}
@media (max-width:768px) {
  .st-key-ta_guide_cards > [data-testid="stVerticalBlock"] {grid-template-columns:1fr}
}
.st-key-ta_hero .st-key-ta_search_box {margin-inline:auto}
.st-key-ta_search_suggestions button {min-height:40px; text-align:left; justify-content:flex-start}
.st-key-ta_search_suggestions button:is(:focus-visible, :hover) {
  outline:2px solid var(--ta-primary); outline-offset:-2px; background:var(--ta-selection)
}
[data-testid="stForm"]:has(.st-key-dg_search) [data-testid="stTextInputRootElement"], [data-testid="stForm"]:has(.st-key-dg_search) button {min-height:44px}
.st-key-ta_home_intro [data-testid="stMarkdownContainer"] {text-align:center}
.st-key-ta_home_intro [data-testid="stMarkdownContainer"] h1 {padding:0; margin:0 0 8px; font-size:36px; line-height:1.2}
.st-key-ta_metrics {text-align:center}
.st-key-ta_metrics [data-testid="stMetricValue"] * {font-size:28px; color:var(--ta-primary); text-align:center}
.st-key-ta_metrics [data-testid="stMetricLabel"] p {font-size:13px; color:var(--ta-muted)}
:is(.st-key-ta_home_cards, .st-key-ta_browse_grid) {
  display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px;
}
.st-key-ta_browse_grid [class*="st-key-ta_result_"] {height:100%; padding:20px}
.st-key-ta_trope_table > [data-testid="stLayoutWrapper"] {border-bottom:1px solid var(--st-border-color, #DCE1CE)}
.st-key-ta_trope_table p {font-size:14px}
[class*="st-key-ta_card_"] button {white-space:normal; min-height:96px; padding:20px; text-align:left;
  justify-content:flex-start; gap:10px; background:var(--ta-surface)}
[class*="st-key-ta_card_"] button p {font-size:13px; color:var(--ta-muted)}
[class*="st-key-ta_card_"] button strong {font-size:16px; color:var(--ta-text)}
[class*="st-key-ta_card_"] button span[data-testid="stIconMaterial"] {font-size:24px}
[class*="st-key-ta_inspector"], .st-key-ta_conditions,.st-key-ta_conditions_association, .st-key-ta_detail_summary,
[class*="st-key-ta_metric_"], [class*="st-key-ta_result_"] {background:var(--ta-surface)}
.st-key-ta_metric_core_1, .st-key-ta_metric_core_2 {min-height:184px}
.st-key-ta_metric_core_1 [data-testid="stMetricValue"] * {font-size:36px}
.st-key-ta_metric_core_2 [data-testid="stMetricValue"] * {font-size:24px}
.st-key-ta_metric_support [data-testid="stMetricValue"] * {font-size:20px}
[class*="st-key-ta_result_"] {gap:4px}
[class*="st-key-ta_result_"] [data-testid="stCaptionContainer"] p {font-size:14px}
[class*="st-key-ta_result_"] [class*="st-key-dg_open_"] button {
  padding:0; border:0; background:transparent; color:var(--ta-primary)
}
[class*="st-key-ta_result_"] [class*="st-key-dg_open_"] button p {font-size:18px; font-weight:600}
.st-key-ta_browse_grid [class*="st-key-dg_open_"] button p {font-size:16px}
[class*="st-key-ta_pages_"] [data-testid="stHorizontalBlock"] {gap:4px; flex-wrap:nowrap}
[class*="st-key-ta_pages_"] button[data-testid^="stBaseButton-"] {min-height:32px; padding:0; width:32px;height:32px}
@container (width < 640px) {
  :is(.st-key-ta_conditions,.st-key-ta_conditions_association, .st-key-ta_core_metrics) [data-testid="stHorizontalBlock"] {flex-direction:column}
  :is(.st-key-ta_conditions,.st-key-ta_conditions_association, .st-key-ta_core_metrics) [data-testid="stColumn"] {width:100%;flex:auto}
}
@container (width < 800px) {
  :is(.st-key-ta_home_cards, .st-key-ta_browse_grid) {grid-template-columns:repeat(2,minmax(0,1fr))}
}
@container (width < 520px) {
  :is(.st-key-ta_home_cards, .st-key-ta_browse_grid) {grid-template-columns:1fr}
}
@media (max-width:768px) {
  [data-testid="stMainBlockContainer"] {width:calc(100% - 32px)}
  .st-key-ta_metrics [data-testid="stHorizontalBlock"] {flex-wrap:wrap; flex-direction:row}
  .st-key-ta_metrics [data-testid="stColumn"] {width:calc((100% - 16px) / 2);flex:0 0 calc((100% - 16px) / 2)}
}

.st-key-ta_conditions_association {gap:12px}
.st-key-ta_conditions_association > [data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"] {gap:12px}
.st-key-ta_conditions_association [data-testid="stWidgetLabel"] {margin-bottom:2px;min-height:0}
.st-key-ta_conditions_association h3 {padding:0 0 6px}
.st-key-ta_conditions_association [data-testid="stExpander"] summary {min-height:40px;padding-block:5px}
[class*="st-key-ta_search_result_"] {padding:16px;gap:8px;background:var(--ta-surface)}
[class*="st-key-ta_search_result_"] [data-testid="stMarkdownContainer"] p {font-size:14px}
[class*="st-key-ta_search_result_"] [data-testid="stCaptionContainer"] p {font-size:13px}
[class*="st-key-ta_search_result_"] [class*="st-key-dg_open_"] button {
  padding:0;border:0;background:transparent;color:var(--ta-primary);min-height:0;
}
[class*="st-key-ta_search_result_"] [class*="st-key-dg_open_"] button p {font-size:18px;font-weight:600}
.st-key-ta_candidate_list {gap:0;min-width:0}
[class*="st-key-ta_candidate_selected_"], [class*="st-key-ta_candidate_clear_"] {
  position:relative;border-bottom:1px solid var(--st-border-color);gap:0;
}
[class*="st-key-ta_candidate_selected_"] button {background:var(--ta-selection)!important;color:var(--ta-text)!important}
.st-key-ta_candidate_list button {justify-content:flex-start;padding:8px 60% 8px 12px;text-align:left;border:0;border-radius:0}
.st-key-ta_candidate_list button > div {justify-content:flex-start}
.st-key-ta_candidate_list button p {font-size:14px}
.ta-candidate-stats {display:grid;grid-template-columns:15fr 14fr 15fr 16fr;font-size:13px;text-align:center;pointer-events:none}
.st-key-ta_candidate_list [data-testid="stElementContainer"]:has(.ta-candidate-stats) {
  position:absolute;right:0;top:50%;transform:translateY(-50%);width:60%;pointer-events:none;
}
@container (width < 640px) {
  .ta-candidate-stats {font-size:11px}
}
[class*="st-key-ta_result_row_"] button[kind="primary"] {
  background:var(--ta-selection); color:var(--ta-text); border-color:var(--ta-primary);
}
[class*="st-key-ta_result_row_"] button p {overflow-wrap:anywhere}
[class*="st-key-ta_sort_headers_"] [data-testid="stHorizontalBlock"],
[class*="st-key-ta_result_row_"] [data-testid="stHorizontalBlock"] {flex-wrap:nowrap}
[class*="st-key-ta_sort_headers_"] [data-testid="stColumn"],
[class*="st-key-ta_result_row_"] [data-testid="stColumn"] {min-width:0}
[class*="st-key-dg_sort_"] button {min-height:36px;line-height:1.2;padding:4px 8px;gap:2px}
[data-testid="stMainBlockContainer"] [class*="st-key-dg_sort_"] button p {
  font-size:13px;line-height:1.2;white-space:normal;overflow:visible;text-overflow:clip;
  overflow-wrap:anywhere;
}
[class*="st-key-dg_sort_"] button [data-testid="stMarkdownContainer"] {overflow:visible}
[class*="st-key-dg_sort_"] [data-testid="stTooltipIcon"] {width:100%;min-width:0}
.st-key-ta_detail_combination > div > [data-testid="stHorizontalBlock"] {
  gap:16px;align-items:start;flex-direction:row-reverse;flex-wrap:nowrap;
}
.st-key-ta_detail_combination > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
  flex:0 0 280px;width:280px;min-width:0;
}
.st-key-ta_detail_combination > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
  flex:1 1 0;width:auto;min-width:0;
}
.st-key-ta_detail_selection {padding:16px;background:var(--ta-surface);overflow-wrap:anywhere}
@container (width < 900px) {
  .st-key-ta_detail_combination > div > [data-testid="stHorizontalBlock"] {flex-direction:column}
  .st-key-ta_detail_combination > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    width:100%!important;flex:auto!important;
  }
}
[data-testid="stDialog"]:has(.st-key-ta_enlarged_network) [role="dialog"] {
  width:min(92vw,1200px);max-width:none;max-height:85dvh;overflow-y:auto;
}
[data-testid="stDialog"]:has(.st-key-ta_enlarged_network) [role="dialog"] {
  padding-bottom:24px;
}
.st-key-ta_enlarged_network {
  box-sizing:border-box;height:min(72.2222dvh,650px)!important;min-height:0;
  flex:none!important;border:1px solid var(--ta-border, light-dark(#DCE1CE,#454E36))!important;border-radius:8px;
}
.st-key-ta_enlarged_network > [data-testid="stElementContainer"] {
  height:100%!important;min-height:0;flex:none!important;
}
:is(.st-key-ta_d6_timeline,.st-key-ta_d6_evolution) > div > [data-testid="stHorizontalBlock"] {
  gap:16px;align-items:start;flex-wrap:nowrap;
}
:is(.st-key-ta_d6_timeline,.st-key-ta_d6_evolution) > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
  flex:1 1 0;min-width:0;
}
:is(.st-key-ta_d6_timeline,.st-key-ta_d6_evolution) > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
  flex:0 0 280px;width:280px;min-width:0;overflow-wrap:anywhere;
}
:is(.st-key-ta_d6_timeline,.st-key-ta_d6_evolution) [data-testid="stText"] {white-space:pre-wrap;overflow-wrap:anywhere}
@container (width < 900px) {
  :is(.st-key-ta_d6_timeline,.st-key-ta_d6_evolution) > div > [data-testid="stHorizontalBlock"] {flex-direction:column}
  :is(.st-key-ta_d6_timeline,.st-key-ta_d6_evolution) > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    width:100%!important;flex:auto!important;
  }
}
.st-key-ta_detail_work_card {padding:20px;background:var(--ta-surface);border-color:var(--ta-border)}

[data-testid="stForm"]:has(.st-key-ta_d6_period) {padding:20px;border:0}
[data-testid="stForm"]:has(.st-key-ta_d6_period) [data-testid="stVerticalBlock"] {gap:12px}
[data-testid="stForm"]:has(.st-key-ta_d6_period) [data-testid="stHorizontalBlock"] {gap:16px}
.st-key-ta_d6_period:not(:has(input:checked)) [data-testid="stColumn"]:not(:first-child) {display:none}
.st-key-ta_d6_period:not(:has(input:checked)) [data-testid="stColumn"]:first-child {width:100%}
:is([class*="st-key-ta_pages_timeline_"], [class*="st-key-ta_pages_d6_"]) {
  max-width:100%; overflow-x:auto;
}
[class*="st-key-ta_d6_list_"] button {min-height:56px;text-align:start;justify-content:flex-start}
[class*="st-key-ta_d6_list_"] button p {overflow-wrap:anywhere}
[class*="st-key-ta_analysis_three_"] button[kind="primary"] {border-color:var(--ta-selection-outline)}
@container (width < 600px) {
  [data-testid="stForm"]:has(.st-key-ta_d6_period) [data-testid="stHorizontalBlock"] {flex-direction:column}
  [data-testid="stForm"]:has(.st-key-ta_d6_period) [data-testid="stColumn"] {width:100%;flex:auto}
}

/* Render the chart, detail and optional list in that order in the DOM. */
:is([class*="st-key-ta_analysis_two_"], [class*="st-key-ta_analysis_three_"])
  > div > [data-testid="stHorizontalBlock"] {
  display:grid; grid-template-columns:minmax(0,68fr) minmax(0,32fr);
  align-items:start; gap:16px;
}
:is([class*="st-key-ta_analysis_two_"], [class*="st-key-ta_analysis_three_"], [class*="st-key-ta_detail_two_"])
  > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
  width:auto; min-width:0; overflow-wrap:anywhere;
}
[class*="st-key-ta_analysis_three_"] > div > [data-testid="stHorizontalBlock"] {
  grid-template-areas:"chart detail" "list detail";
}
[class*="st-key-ta_analysis_three_"] > div > [data-testid="stHorizontalBlock"] > :nth-child(1) {grid-area:chart}
[class*="st-key-ta_analysis_three_"] > div > [data-testid="stHorizontalBlock"] > :nth-child(2) {grid-area:detail}
[class*="st-key-ta_analysis_three_"] > div > [data-testid="stHorizontalBlock"] > :nth-child(3) {grid-area:list}
@container (width >= 1120px) {
  [class*="st-key-ta_analysis_three_"] > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:var(--ta-list-width,176px) minmax(0,1fr) 320px;
    grid-template-areas:"list chart detail";
  }
  [class*="st-key-ta_analysis_three_evolution_"] {--ta-list-width:240px}
}
@container (width >= 1200px) {
  [class*="st-key-ta_analysis_two_"] > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:minmax(0,1fr) 320px;
  }
}
@container (width >= 900px) {
  .st-key-ta_analysis_two_similarity > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:minmax(0,2fr) minmax(0,1fr);
  }
}
@container (width >= 1200px) {
  .st-key-ta_analysis_two_similarity > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:minmax(0,1fr) 400px;
  }
}
.st-key-ta_d5_axis_inputs > div > [data-testid="stHorizontalBlock"] {gap:16px}
@container (width < 900px) {
  .st-key-ta_d5_axis_inputs > div > [data-testid="stHorizontalBlock"] {flex-direction:column}
  .st-key-ta_d5_axis_inputs > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    width:100%;flex:auto;
  }
}
@container (width < 900px) {
  :is([class*="st-key-ta_analysis_two_"], [class*="st-key-ta_analysis_three_"])
    > div > [data-testid="stHorizontalBlock"] {grid-template-columns:minmax(0,1fr)}
  [class*="st-key-ta_analysis_three_"] > div > [data-testid="stHorizontalBlock"] {
    grid-template-areas:"chart" "detail" "list";
  }
}
[class*="st-key-ta_detail_two_"] > div > [data-testid="stHorizontalBlock"] {
  display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); align-items:start; gap:16px;
}
@container (width < 800px) {
  [class*="st-key-ta_detail_two_"] > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:minmax(0,1fr);
  }
}
.st-key-ta_detail_metrics > div > [data-testid="stHorizontalBlock"] {
  display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;
}
.st-key-ta_detail_metrics > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
  width:100%; min-width:0;
}
.st-key-ta_detail_metrics [class*="st-key-ta_work_stat_"] {
  box-sizing:border-box; width:100%; padding:16px; min-height:88px;
}
.st-key-ta_detail_metrics [data-testid="stMetricLabel"] p {
  font-size:14px; white-space:normal; overflow-wrap:anywhere;
  overflow:visible; text-overflow:clip;
}
.st-key-ta_detail_metrics [data-testid="stMetricValue"] {font-size:28px}
:is(.st-key-ta_detail_summary,.st-key-ta_detail_combination,[class*="st-key-ta_detail_two_"])
  .stButton > button:not([data-testid="stBaseButton-tertiary"]) {min-height:40px}
[class*="st-key-ta_detail_row_"] {min-height:56px;justify-content:center}
[class*="st-key-ta_detail_row_"] button p {white-space:normal;overflow-wrap:anywhere}
[class*="st-key-ta_detail_row_"] [role="progressbar"] {height:8px}
@container (width >= 800px) {
  .st-key-ta_detail_two_character_overview > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:280px minmax(0,1fr);
  }
  .st-key-ta_detail_two_similarity > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:minmax(0,2fr) minmax(0,1fr);
  }
}
@container (width < 800px) {
  .st-key-ta_detail_metrics > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
}
@container (width < 460px) {
  .st-key-ta_detail_metrics > div > [data-testid="stHorizontalBlock"] {
    grid-template-columns:minmax(0,1fr);
  }
}
[class*="st-key-ta_result_row_"] {position:relative; min-height:36px; justify-content:center}
[class*="st-key-ta_result_row_"] button {position:static; text-align:start; justify-content:flex-start}
[class*="st-key-ta_result_row_"] button::after {content:""; position:absolute; inset:0; cursor:pointer}
[class*="st-key-ta_result_row_"]:has(button[kind="primary"]) {border-color:var(--ta-selection-outline)}
[class*="st-key-ta_result_row_"] :is(button p, [data-testid="stText"]) {
  font-size:14px; white-space:pre-wrap; overflow-wrap:anywhere; font-variant-numeric:tabular-nums;
}
[class*="st-key-ta_candidate_selected_"] {box-shadow:inset 3px 0 var(--ta-selection-outline)}
.st-key-ta_candidate_list button p {overflow-wrap:anywhere}
[class*="st-key-ta_card_"] button {min-height:56px}
</style>
""".replace("__TA_SELECTION_OUTLINE_LIGHT__", SELECTION_OUTLINE["light"]).replace(
    "__TA_SELECTION_OUTLINE_DARK__", SELECTION_OUTLINE["dark"]
)


# Streamlit's automatic threshold is narrower than the navigation breakpoint.
# Use the native button once on first render, leaving the user's subsequent choice intact.
_UI_BEHAVIOR = """
<script>
requestAnimationFrame(() => {
  const root = document.documentElement;
  if (root.dataset.taUiReady) return;
  root.dataset.taUiReady = "true";
  // Streamlit exposes placeholder text but has no option for the empty-list label.
  const localizeEmptyOptions = () => {
    for (const label of document.querySelectorAll('[role="listbox"][data-empty="true"] [role="option"] span')) {
      if (label.textContent === "No results") label.textContent = "해당하는 항목이 없습니다";
    }
  };
  new MutationObserver(localizeEmptyOptions).observe(document.body, {
    childList: true, subtree: true, characterData: true
  });
  localizeEmptyOptions();
  if (matchMedia("(width < 1024px)").matches) {
    document.querySelector('[data-testid="stSidebar"][data-collapsed="false"] button[aria-label="Collapse sidebar"]')?.click();
  }
});
</script>
"""


_BUSY = """
<style>
[data-testid="stStatusWidgetRunningIcon"] {
  width:auto !important;
  min-width:max-content;
  white-space:nowrap;
  gap:7px;
  font-size:14px;
  font-weight:600;
  color:var(--text-color,inherit);
}
[data-testid="stStatusWidgetRunningIcon"] > :is(svg,img) {display:none !important}
[data-testid="stStatusWidgetRunningIcon"]::before {
  content:"";
  width:13px;
  height:13px;
  border:2px solid currentColor;
  border-right-color:transparent;
  border-radius:50%;
  animation:ta-working .85s linear infinite;
}
[data-testid="stStatusWidgetRunningIcon"]::after {content:"처리 중"}
@keyframes ta-working {to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce) {
  [data-testid="stStatusWidgetRunningIcon"]::before {animation:none}
}
</style>
"""


def render_styles(width: int = 960, *, navigation: bool = False) -> None:
    marker = f'<span hidden class="ta-layout-marker ta-width-{width}"></span>'
    script = _UI_BEHAVIOR if navigation else ""
    st.html(
        marker + _STYLES + _BUSY + _icon_styles() + script,
        unsafe_allow_javascript=navigation,
    )
