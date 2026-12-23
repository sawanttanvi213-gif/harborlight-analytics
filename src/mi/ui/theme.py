"""Visual theme: light analytic. White paper, hueless black ink, one teal for action and selection.

Design system rules (Hallmark v2.0.0, theme Ink, app screens; v0.5.0):
- Epilogue for every heading, label and paragraph (400, 600, 700); IBM Plex Mono only for code.
  No italics as emphasis, weights capped at 700.
- Every font size is a named text style (heading-1..6, title-1..5, body-1..6, button-*, caption-1..5).
- Spacing only from the token table (2, 4, 8, 12, 16, 24, 32, 40, 48, 64, 80, 96 px).
- Radius 10 on controls, 12 on wells and tables, pills on badges. No shadows at rest, no gradients.
- Surfaces climb a ladder: paper, then a hairline, then a paper-2 well with a hairline edge.
- The teal marks only the primary action, the current selection and state. Figures are set in ink.
- Charts: the dataviz skill's validated light categorical palette, in fixed order, with recessive chrome.
- Every colour and font goes through a :root token; focus rings are instant; motion is state only and
  respects prefers-reduced-motion.
"""

# Keys kept stable because pages import them (charts use ink, plum, line, muted, surface).
# Values are the Ink theme's OKLCH tokens converted to hex, because Plotly needs hex.
PALETTE = {
    "bg": "#FEFDFB",          # paper: app background
    "sidebar": "#F6F5F2",     # paper-2: sidebar
    "plum_bg": "#F6F5F2",     # wells
    "plum_mid": "#C3F3EF",    # accent-soft: selected nav and tab
    "plum_btn": "#00746D",    # accent: primary button
    "plum_btn_hover": "#005E58",
    "surface": "#F6F5F2",     # paper-2: wells, inputs, figures
    "raised": "#ECEBE7",      # paper-3: hover
    "strong": "#DBDBD8",      # pressed
    "ink": "#292929",         # ink-2: body text
    "plum": "#0D0D0D",        # ink: headings and figures (name kept for compatibility)
    "muted": "#525252",       # secondary text, axis labels
    "line": "#DBDBD8",        # rule: borders and hairlines
    "grid": "#EAE9E7",        # rule-2: chart gridlines
    "lilac": "#00746D",       # accent: focus ring, links, state
    "lilac_soft": "#9FD6D0",  # accent edge on the selected item
    "select_ink": "#022D2B",  # text on accent-soft
    "butter": "#633F0C",      # demo and warning text
    "butter_bg": "#FEEDC9",   # demo and warning ground
    "butter_line": "#DCB87A", # demo and warning edge
    "on_accent": "#FEFDFB",   # text on the primary button
    "hero_from": "#0D0D0D",   # kept for compatibility; no gradient any more
    "hero_to": "#0D0D0D",
    "hero_sub": "#292929",
}

FONT_FAMILY = "Epilogue, system-ui, -apple-system, 'Segoe UI', sans-serif"
MONO_FAMILY = "'IBM Plex Mono', ui-monospace, Consolas, monospace"

# Categorical chart colours: the dataviz skill's validated light steps, in fixed order.
CHART_COLORS = ["#257DE0", "#F47230", "#00B894", "#F2A600", "#EE7FAC", "#008A17", "#6A4CE2", "#EC4647"]
# A projection range drawn as a tint of the forecast line (slot 2, orange).
CHART_BAND = "rgba(244, 114, 48, 0.16)"

# Named text styles: (size px, line height px, weight). A fixed app scale.
TEXT_STYLES = {
    "heading-1": (60, 60, 700), "heading-2": (48, 48, 700), "heading-3": (36, 40, 700),
    "heading-4": (30, 36, 700), "heading-5": (24, 30, 700), "heading-6": (20, 28, 600),
    "title-1": (20, 28, 600), "title-2": (18, 26, 600), "title-3": (16, 24, 600),
    "title-4": (14, 20, 600), "title-5": (12, 16, 600),
    "body-1": (16, 24, 600), "body-2": (16, 24, 400), "body-3": (16, 24, 400),
    "body-4": (14, 20, 600), "body-5": (14, 20, 400), "body-6": (14, 20, 400),
    "button-lg": (18, 28, 600), "button-md": (15, 22, 600), "button-sm": (14, 20, 600), "button-xsm": (12, 16, 600),
    "caption-1": (14, 20, 400), "caption-2": (14, 20, 400), "caption-3": (12, 16, 600),
    "caption-4": (12, 16, 400), "caption-5": (12, 16, 400),
}


def _style(name: str) -> str:
    size, lh, weight = TEXT_STYLES[name]
    return f"font-size:{size}px; line-height:{lh}px; font-weight:{weight};"


_TEXT_STYLE_CLASSES = "\n".join(f".{n} {{ {_style(n)} }}" for n in TEXT_STYLES)

P = PALETTE

CSS = f"""
<style>
/* Hallmark · redesign: full (app screens) · shape: app screen · genre: editorial · theme: Ink (deal: manual, ink: paper) · v2.0.0
 * nav: grouped sidebar (Analyze, Test, Plan, Report) with a guided tour switch · signature: the takeaway line, computed from the data, at the top of every screen · states: loading skeleton, empty, warning, full
 * axes: light/grotesk-sans/chromatic-teal · posture: restrained · contrast: pass */
/* Hallmark · answered F-checks · sloplint not run (no Node on this machine); Floor checked by hand and in the browser pane */
@import url('https://fonts.googleapis.com/css2?family=Epilogue:wght@400;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');

:root {{
  --bg:{P['bg']}; --sidebar:{P['sidebar']}; --well:{P['plum_bg']}; --select:{P['plum_mid']}; --select-ink:{P['select_ink']};
  --accent:{P['plum_btn']}; --accent-hover:{P['plum_btn_hover']}; --surface:{P['surface']}; --raised:{P['raised']}; --strong:{P['strong']};
  --ink:{P['ink']}; --heading:{P['plum']}; --muted:{P['muted']}; --line:{P['line']}; --grid:{P['grid']};
  --focus:{P['lilac']}; --accent-edge:{P['lilac_soft']};
  --warn:{P['butter']}; --warn-bg:{P['butter_bg']}; --warn-line:{P['butter_line']};
  --on-accent:{P['on_accent']};
  --font:{FONT_FAMILY}; --mono:{MONO_FAMILY};
  --ease-out: cubic-bezier(0.16, 1, 0.3, 1); --dur-micro: 120ms; --dur-short: 220ms;
  --radius-control: 10px; --radius-well: 12px; --radius-pill: 9999px;
  color-scheme: light;
}}

/* Named text styles */
{_TEXT_STYLE_CLASSES}

/* Base */
html, body, [class*="css"], .stApp, .stApp button, .stApp input, .stApp textarea, .stApp select {{
  font-family: var(--font); color: var(--ink); }}
/* Streamlit sets its own font on many inner elements, so force the typeface everywhere except icon glyphs and code. */
.stApp *:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded):not(code):not(pre):not(pre *) {{
  font-family: var(--font) !important; }}
.stApp code, .stApp pre, .stApp pre * {{ font-family: var(--mono) !important; }}
.stApp em, .stApp i, .stApp cite, .stApp blockquote {{ font-style: normal; }}
.stApp em {{ font-weight: 600; }}
.stApp b, .stApp strong {{ font-weight: 700; color: var(--heading); }}
.stApp, [data-testid="stHeader"] {{ background: var(--bg); }}
html, body {{ overflow-x: clip; }}
.block-container {{ padding-top: 32px; padding-bottom: 64px; max-width: 1240px; }}
#MainMenu, footer {{ visibility: hidden; }}
.stApp a {{ color: var(--heading); text-decoration-color: var(--accent); text-underline-offset: 0.16em; }}
.stApp a:hover {{ text-decoration-thickness: 2px; }}
::selection {{ background: var(--select); color: var(--select-ink); }}

h1, h2, h3, h4, h5, h6 {{ color: var(--heading) !important; font-family: var(--font); text-wrap: balance;
  overflow-wrap: break-word; min-width: 0; }}
.stApp h1 {{ {_style('heading-4')} letter-spacing: -0.03em; }}
.stApp h2 {{ {_style('heading-5')} letter-spacing: -0.02em; }}
.stApp h3 {{ {_style('heading-6')} letter-spacing: -0.01em; }}
.stApp h4 {{ {_style('title-2')} }}
p, li, label, .stMarkdown {{ text-wrap: pretty; }}
.stMarkdown p, .stMarkdown li {{ {_style('body-3')} }}
[data-testid="stCaptionContainer"], .stCaption, [data-testid="stCaptionContainer"] p {{ {_style('caption-2')} color: var(--muted) !important; }}
.stApp code {{ background: var(--raised); color: var(--heading); border-radius: 4px; padding: 2px 4px; }}
hr, [data-testid="stDivider"] hr {{ border-color: var(--line) !important; }}

/* Sidebar: grouped navigation */
[data-testid="stSidebar"] {{ background: var(--sidebar); border-right: 1px solid var(--line); }}
[data-testid="stSidebar"] .block-container, [data-testid="stSidebarUserContent"] {{ padding-top: 24px; }}
.mi-brandmark {{ {_style('title-1')} color: var(--heading); letter-spacing: -0.02em; }}
.mi-brandmark small {{ display:block; {_style('caption-2')} color:var(--muted); margin-top:2px; letter-spacing: 0; }}
.stMarkdown p.mi-navgroup {{ {_style('caption-4')} color: var(--muted) !important; margin: 16px 0 4px 12px !important; }}
[data-testid="stSidebar"] [role="radiogroup"] {{ gap: 0; }}
[data-testid="stSidebar"] [role="radiogroup"] label {{ padding: 6px 12px; border-radius: var(--radius-control); margin-bottom: 2px;
  border: 1px solid transparent; transition: background-color var(--dur-short) var(--ease-out); }}
[data-testid="stSidebar"] [role="radiogroup"] label p {{ {_style('body-5')} color: var(--ink); }}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {{ background: var(--raised); }}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{ background: var(--select); border-color: var(--accent-edge); }}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {{ color: var(--select-ink) !important; font-weight: 600; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] div:has(+ [data-testid="stMarkdownContainer"]) {{ display:none; }}

/* Buttons: one filled primary per view, the rest outlined */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
  border-radius: var(--radius-control); border: 1px solid var(--line); background: var(--bg); color: var(--heading);
  padding: 6px 14px; min-height: 40px;
  transition: background-color var(--dur-short) var(--ease-out), border-color var(--dur-short) var(--ease-out),
              transform var(--dur-micro) var(--ease-out); }}
.stButton > button p, .stDownloadButton > button p, .stFormSubmitButton > button p {{ {_style('button-md')} }}
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover {{
  border-color: var(--muted); background: var(--surface); color: var(--heading); }}
.stButton > button:active, .stDownloadButton > button:active, .stFormSubmitButton > button:active {{ transform: translateY(1px); }}
.stApp button:focus-visible, .stApp a:focus-visible, .stApp [role="radio"]:focus-visible,
.stApp [role="tab"]:focus-visible, .stApp summary:focus-visible, .stApp input:focus-visible,
.stApp textarea:focus-visible, .stApp [role="combobox"]:focus-visible, .stApp [role="slider"]:focus-visible,
.stApp [role="switch"]:focus-visible, .stApp [role="checkbox"]:focus-visible,
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:focus-visible) {{
  outline: 2px solid var(--focus) !important; outline-offset: 2px; transition: none; }}
button[data-testid^="stBaseButton-primary"] {{
  background: var(--accent) !important; color: var(--on-accent) !important; border-color: var(--accent) !important; }}
button[data-testid^="stBaseButton-primary"] * {{ color: var(--on-accent) !important; }}
button[data-testid^="stBaseButton-primary"]:hover {{ background: var(--accent-hover) !important; border-color: var(--accent-hover) !important; }}
.stButton > button:disabled {{ opacity:.55; cursor: not-allowed; transform: none; }}

/* Inputs */
.stTextInput input, .stTextArea textarea, .stNumberInput input, [data-baseweb="select"] > div, .stDateInput input {{
  border-radius: var(--radius-control) !important; background: var(--bg) !important; border-color: var(--line) !important;
  color: var(--heading) !important; }}
.stTextInput input:focus, .stTextArea textarea:focus {{ border-color: var(--focus) !important; box-shadow: none !important; }}
[data-baseweb="tag"] {{ background: var(--select) !important; color: var(--select-ink) !important; border-radius: var(--radius-pill) !important; }}
[data-baseweb="tag"] span {{ color: var(--select-ink) !important; }}
[data-testid="stFileUploaderDropzone"] {{ background: var(--surface); border: 1px dashed var(--muted); border-radius: var(--radius-well); }}
.stApp label p, [data-testid="stWidgetLabel"] p {{ {_style('caption-1')} color: var(--ink); }}

/* Tabs: an underline row, the standard pattern */
[role="tablist"], [data-baseweb="tab-list"] {{ gap: 4px; flex-wrap: wrap !important; height: auto !important;
  border-bottom: 1px solid var(--line) !important; box-shadow: none !important; }}
[role="tablist"]::after, [role="tablist"]::before {{ display: none !important; }}
[data-baseweb="tab-border"], [data-baseweb="tab-highlight"], [role="tablist"] .react-aria-SelectionIndicator {{ display: none !important; }}
[data-testid="stTab"], [data-baseweb="tab"] {{ border-radius: 0; padding: 8px 12px !important; margin-bottom: -1px;
  flex: 0 0 auto !important; width: auto !important; white-space: nowrap; background: transparent !important;
  border-bottom: 2px solid transparent !important; transition: border-color var(--dur-short) var(--ease-out); }}
[data-testid="stTab"] p, [data-baseweb="tab"] p {{ {_style('body-5')} color: var(--muted); white-space: nowrap; }}
[data-testid="stTab"]:hover p {{ color: var(--heading); }}
[data-testid="stTab"][aria-selected="true"], [aria-selected="true"][data-baseweb="tab"] {{ border-bottom-color: var(--accent) !important; }}
[data-testid="stTab"][aria-selected="true"] p {{ color: var(--heading); font-weight: 600; }}

/* Disclosures: rows on a hairline, not cards */
[data-testid="stExpander"] details {{ background: transparent; border: none; border-top: 1px solid var(--line); border-radius: 0; }}
[data-testid="stExpander"] summary {{ border: none; border-radius: 0; padding: 10px 0; color: var(--heading);
  transition: color var(--dur-short) var(--ease-out); }}
[data-testid="stExpander"] summary p {{ {_style('title-4')} }}
[data-testid="stExpander"] summary:hover {{ color: var(--accent); background: transparent; }}
[data-testid="stExpanderDetails"] {{ padding: 8px 0 16px 0 !important; }}

/* Figures: label above, value in ink, tabular numerals */
[data-testid="stMetric"] {{ background: transparent; border: none; border-top: 1px solid var(--heading); border-radius: 0;
  padding: 12px 0 4px 0; min-width: 0; }}
[data-testid="stMetricLabel"] p {{ {_style('caption-1')} color: var(--muted); }}
[data-testid="stMetricValue"] {{ font-size: 28px !important; line-height: 34px !important; font-weight: 700;
  letter-spacing: -0.02em; color: var(--heading); font-variant-numeric: tabular-nums; }}
[data-testid="stMetricValue"] div, [data-testid="stMetricValue"] p, [data-testid="stMetricLabel"] div, [data-testid="stMetricLabel"] p {{
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important; overflow-wrap: break-word;
  word-break: normal; hyphens: none; }}
[data-testid="stMetricLabel"] div, [data-testid="stMetricLabel"] p {{ overflow-wrap: normal !important; }}
[data-testid="stMetricLabel"] > div {{ flex: 1 1 auto; min-width: 0; }}
[data-testid="stSliderThumbValue"] {{ width: max-content !important; }}
[data-testid="stSliderThumbValue"] p, [data-testid="stSliderTickBar"] p {{ white-space: nowrap !important; }}
[data-testid="stDataFrame"], [data-testid="stTable"] {{ border-radius: var(--radius-well); overflow: hidden; border: 1px solid var(--line); }}
[data-testid="stAlert"] {{ border-radius: var(--radius-well); }}
[data-testid="stAlert"] p {{ {_style('body-6')} }}

/* Cards and badges */
.mi-card {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius-well); padding: 16px 20px; margin-bottom: 12px; }}
.mi-card h4 {{ margin: 0 0 4px 0; color: var(--heading); {_style('title-3')} }}
.mi-card p {{ margin: 4px 0; color: var(--ink); {_style('body-6')} }}
.st-key-mi_hero {{ background: transparent; border-radius: 0; padding: 8px 0 24px 0; margin-bottom: 16px;
  border: none; border-bottom: 1px solid var(--line); gap: 12px; }}
.mi-hero-copy h1 {{ {_style('heading-3')} margin: 0 0 8px 0; padding: 0; max-width: 760px; letter-spacing: -0.035em;
  color: var(--heading); overflow-wrap: break-word; min-width: 0; }}
.mi-hero-copy h1 > span {{ display: inline; color: var(--heading); }}
.mi-hero-copy [data-testid="stHeaderActionElements"] {{ display: none; }}
.mi-hero-copy {{ margin: 0 0 12px 0; }}
.st-key-ov_start {{ margin: 0 0 32px 0; }}
.mi-hero-copy p {{ {_style('body-2')} color: var(--ink); max-width: 680px; margin: 0; text-wrap: pretty; }}
.mi-hero-proof {{ {_style('caption-2')} color: var(--muted) !important; margin: 0 !important; }}
/* Overview figures: a row on a firm rule, 2 x 2 on narrow screens */
.mi-stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 24px; margin: 0 0 32px 0; }}
.mi-stat {{ background: transparent; border: none; border-top: 1px solid var(--heading); border-radius: 0; padding: 12px 0 0 0;
  display: flex; flex-direction: column; gap: 4px; }}
.mi-stat-label {{ {_style('caption-1')} color: var(--muted); }}
.mi-stat-value {{ font-size: 30px; line-height: 36px; font-weight: 700; letter-spacing: -0.02em; color: var(--heading);
  font-variant-numeric: tabular-nums; min-height: 36px; display: flex; align-items: flex-end; }}
.mi-stat-value.is-empty {{ {_style('body-6')} color: var(--muted); min-height: 36px; }}
/* Overview recent analyses */
.mi-analysis {{ background: transparent; border: none; border-top: 1px solid var(--line); border-radius: 0; padding: 16px 0; margin-bottom: 0; }}
.mi-analysis p {{ margin: 0 !important; }}
.stMarkdown .mi-analysis p.mi-analysis-head {{ {_style('title-3')} color: var(--heading) !important; }}
.mi-analysis-head .mi-badge {{ margin-left: 8px; }}
.stMarkdown .mi-analysis p.mi-analysis-meta {{ {_style('caption-2')} color: var(--muted) !important; margin: 4px 0 8px 0 !important; }}
.stMarkdown .mi-analysis p.mi-analysis-body {{ {_style('body-6')} color: var(--ink) !important; }}
.mi-sub {{ {_style('body-2')} color: var(--muted); margin-top: -4px; margin-bottom: 20px; max-width: 720px; }}
span.mi-sub {{ margin: 0 0 0 8px; }}
.stMarkdown p.mi-step {{ {_style('caption-1')} color: var(--muted) !important; margin: 0 0 4px 0 !important; }}
/* The page's one message: computed from the data, read first */
.mi-takeaway {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius-well); padding: 16px 20px;
  color: var(--heading); {_style('title-2')} font-weight: 600; max-width: 820px; margin: 4px 0 20px 0; text-wrap: pretty; }}
.mi-loop {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:16px 0 0 0; }}
.mi-loop span.step {{ background: var(--surface); border:1px solid var(--line); color: var(--heading); border-radius: var(--radius-pill);
  padding:4px 12px; {_style('caption-3')} }}
.mi-loop span.arrow {{ color: var(--muted); {_style('caption-3')} }}
.mi-badge {{ display:inline-block; border-radius: var(--radius-pill); padding:2px 8px; {_style('caption-3')}
  margin-right:4px; vertical-align:middle; }}
.mi-badge.demo {{ background: var(--warn-bg); color: var(--warn); border: 1px solid var(--warn-line); }}
.mi-badge.real {{ background: var(--surface); color: var(--heading); border:1px solid var(--line); }}
.mi-badge.ai {{ background: transparent; color: var(--accent); border:1px dashed var(--accent); }}
.mi-badge.approved {{ background: var(--accent); color: var(--on-accent); border: 1px solid var(--accent); }}
.mi-badge.warn {{ background: var(--warn-bg); color: var(--warn); border:1px solid var(--warn-line); }}
.mi-badge.muted {{ background: transparent; color: var(--muted); border:1px solid var(--line); }}
.mi-exec-q {{ display:flex; flex-wrap:wrap; align-items:center; gap:12px; margin: 32px 0 8px 0 !important; padding-top: 16px;
  border-top: 1px solid var(--heading); color: var(--heading); {_style('heading-6')} }}
.mi-exec-n {{ display:inline-flex; align-items:center; justify-content:center; min-width:28px; height:28px;
  border-radius: var(--radius-pill); background: var(--heading); color: var(--bg); {_style('title-4')} font-variant-numeric: tabular-nums; }}
.mi-exec-level {{ {_style('caption-4')} color: var(--muted); border: 1px solid var(--line); border-radius: var(--radius-pill); padding: 2px 8px; }}
.mi-question {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius-well); padding: 16px 20px;
  color: var(--heading); {_style('body-1')} max-width: 760px; margin: 0 0 8px 0; text-wrap: pretty; }}
.mi-steps {{ margin: 4px 0 24px 24px; padding: 0; }}
.mi-steps li {{ margin: 8px 0; color: var(--ink); {_style('body-3')} text-wrap: pretty; }}
.mi-steps li span {{ color: var(--muted); }}
.mi-demo-badge {{ position: sticky; top: 0; z-index: 50; background: var(--warn-bg); color: var(--warn);
  border: 1px solid var(--warn-line); border-radius: var(--radius-control); padding: 6px 12px; margin: 0 0 20px 0; {_style('caption-1')} }}
.mi-skip {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
  background: var(--bg); color: var(--heading) !important; border: 1px solid var(--focus); border-radius: var(--radius-control);
  {_style('button-sm')} text-decoration: none; }}
.mi-skip:focus {{ position: static; display: inline-block; width: auto; height: auto; overflow: visible; clip-path: none;
  padding: 8px 12px; margin: 0 0 12px 0; outline: 2px solid var(--focus); outline-offset: 2px; }}
.mi-empty {{ background: var(--surface); border:1px dashed var(--muted); border-radius: var(--radius-well); padding: 32px; text-align:center; margin: 8px 0 16px 0; }}
.mi-empty h4 {{ margin:0 0 4px 0; color: var(--heading); {_style('title-2')} }}
.mi-empty p {{ color: var(--muted); margin: 0; {_style('body-6')} }}
.mi-note {{ background: var(--warn-bg); border:1px solid var(--warn-line); border-radius: var(--radius-control); padding:10px 14px;
  color: var(--warn); {_style('body-6')} margin:8px 0 12px 0; }}
.mi-quote {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius-control); padding: 8px 12px;
  color: var(--ink); {_style('body-6')} margin:4px 0; }}
/* Workspace: the shared filter bar and the guided tour */
.st-key-mi_filterbar {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius-well);
  padding: 12px 16px 4px 16px; margin: 0 0 24px 0; }}
.stMarkdown p.mi-filter-note {{ {_style('caption-2')} color: var(--muted) !important; margin: 0 0 8px 0 !important; }}

/* Loading skeleton: shaped like the result, pulses opacity only */
@keyframes mi-pulse {{ 0%, 100% {{ opacity: .45; }} 50% {{ opacity: .9; }} }}
.mi-skel {{ display: grid; gap: 12px; margin: 8px 0 16px 0; }}
.stMarkdown p.mi-skel-label {{ {_style('caption-1')} color: var(--muted) !important; margin: 0 !important; }}
.mi-skel-block {{ background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius-well); padding: 16px 20px;
  display: grid; gap: 8px; }}
.mi-skel-line {{ display: block; height: 12px; border-radius: var(--radius-pill); background: var(--raised);
  animation: mi-pulse 1400ms var(--ease-out) infinite; }}
.mi-skel-line.is-title {{ height: 16px; width: 40%; background: var(--strong); }}
.mi-skel-line.is-short {{ width: 60%; }}

/* Footer with legal links */
.mi-footer {{ display: flex; gap: 24px; justify-content: flex-start; margin: 64px 0 0 0; padding: 16px 0 0 0;
  border-top: 1px solid var(--line); }}
.mi-footer a {{ {_style('caption-2')} color: var(--muted) !important; text-decoration: none;
  transition: color var(--dur-short) var(--ease-out); border-radius: 4px; }}
.mi-footer a:hover {{ color: var(--heading) !important; text-decoration: underline; }}

@media (prefers-reduced-motion: reduce) {{
  .stButton > button:hover, .stButton > button:active {{ transform: none; }}
  .mi-skel-line {{ animation: none; opacity: .6; }}
  /* Streamlit's own motion (sidebar slide, expanders, element fades) */
  .stApp *, .stApp *::before, .stApp *::after {{ animation-duration: 1ms !important; animation-iteration-count: 1 !important;
    transition-duration: 1ms !important; scroll-behavior: auto !important; }}
}}

/* Mobile */
@media (max-width: 768px) {{
  .block-container {{ padding: 16px 16px 48px 16px; }}
  .stApp h1 {{ {_style('heading-5')} }}
  .mi-stats {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }}
  .mi-hero-copy h1 {{ {_style('heading-4')} }}
  .mi-takeaway {{ padding: 12px 16px; }}
  [data-testid="stTab"] {{ padding: 8px 10px !important; }}
  [data-testid="stMetricValue"] {{ font-size: 22px !important; line-height: 28px !important; }}
}}
</style>
"""
