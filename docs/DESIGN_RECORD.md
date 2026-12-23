# Design record

The short list of approved and rejected design choices. Check this before changing any UI.
Source of truth for values: `src/mi/ui/theme.py`. Since v0.5.0 the rules come from Hallmark (theme Ink, app screens).

## Approved (v0.5.0, light analytic, chosen by the user for a senior marketing analyst audience)

**Look**: light analytic. Paper `#FEFDFB`, wells `#F6F5F2`, hairlines `#DBDBD8`, ink `#0D0D0D` (headings, figures) and
`#292929` (body), muted `#525252`. One teal `#00746D` marks only the primary action, the current selection and state;
selection fill `#C3F3EF`. Demo and warning notes: `#633F0C` on `#FEEDC9`.

**Font**: Epilogue (400, 600, 700) for everything; IBM Plex Mono only for code. No italics as emphasis.

**Surfaces**: paper, then a hairline, then a well with a hairline edge. Figures sit on a 1px ink rule, not in cards.
Tabs are an underline row. Disclosures are rows on a hairline. Radius 10 on controls, 12 on wells, pills on badges.
No shadows at rest, no gradients (the v0.4 hero text gradient is retired).

**Charts**: the dataviz skill's validated light categorical palette, fixed order
`#257DE0 #F47230 #00B894 #F2A600 #EE7FAC #008A17 #6A4CE2 #EC4647`; gridlines `#EAE9E7`, tick labels muted;
a projection range is a 16% tint of the forecast line.

**Navigation**: the analyst workspace is the default: the sidebar groups pages by task (Analyze, Test, Plan, Report),
analysis disclosures (details, filters, diagnostics, method notes) open by default, and the Channel performance
filters share one selection across their views. A Guided tour switch restores the numbered eight-step story with
Back and Next, step labels and folded details.

## Superseded (v0.4.x dark plum system, kept for the record)


**Font**: Manrope only (400, 500, 600, 700). No italics, no 900. Monospace only for IDs and code.

**Text styles**: named styles only (`heading-1` … `caption-5`), every size on the Tailwind scale.
Page title = Heading 4 (30/36). Section = Heading 5 (24/32). Hero = Heading 2 (48/48). Card title = Title 3 (16/24).
Body = Body 3 (16/24); notes and card copy = Body 6 (14/20); badges = Caption 3 (12/16).

**Colours** (dark theme, chosen by the user):

| Role | Value |
|---|---|
| Page background | `#131209` |
| Cards, inputs | `#1F1F1F` |
| Hover / raised | `#272727` |
| Sidebar (plum tint) | `#1A1220` |
| Hero surface (plum tint) | `#26162F` |
| Brand plum: selected nav, tabs, pills | `#3A1D4D` |
| Primary button | `#5B3A73`, hover `#6E4A88`, white text |
| Accent text, metric values, focus ring | lilac `#CDBFE9` |
| Demo labels and notes | butter `#F1DE8A` |
| Text / muted | `#ECE8F2` / `#9C96A6` |
| Hero heading | text gradient `#FFFFFF` → `#9B9B9B` (text only) |
| Charts | dataviz skill's validated dark palette, fixed order: `#338CED #E76624 #00A888 #D28E05 …` |

**Spacing**: 0, 2, 4, 8, 12, 16, 24, 32, 40, 48, 64, 80, 96 px only.

**Radius**: Tailwind steps. Buttons and inputs 12, cards 16, hero 24, nav and tabs 8, badges full.

**Buttons**: 8px × 12px padding, Button-md text, 12px radius. One primary (plum) per view; the rest are
secondary (surface + border). Hover lifts 1px, active scales to 0.98, visible lilac focus ring.

**Motion**: `cubic-bezier(0.22,1,0.36,1)`; 300ms for colour, 700ms rise for cards; plain fade under reduced motion.

**Copy**: sentence case, no hyphens in UI text, short. Keep the honesty caveats (demo labels, "cannot prove cause",
"not full CAC", "associations only"), but one line each.

## Rejected (v0.4.x)

| Choice | Why |
|---|---|
| Inter, Fraunces serif, two typefaces | Skill bans Inter; one typeface per site |
| Light ivory theme | User asked for dark |
| All-black dark theme with no colour | User asked to keep the plum |
| Background gradients, decorative gradients | Skill rule; gradient only on hero heading text |
| One-sided borders (sidebar edge, tab underline, quote bar) | Skill rule |
| Setting the font in `.streamlit/config.toml` | Stalled the first page render; font is forced in CSS instead |
| Plum and lilac as chart colours | Not validated for colour blindness (no Node here to run the checker) |
| Fake testimonials, invented stats, filler cards | Audit brief; numbers on screen must come from the database |
| Raw italics for emphasis (`<em>`) | Skill rule; `em` renders as semibold |
| Circular spinners (`st.spinner`) | Skill rule; use `loading_skeleton()` shaped like the result |
| Raw IDs in success messages | Calm, specific messages: "Learning saved to Harborlight Voyages." |

## Change log

- Overview audit (2026-12-18): five issues logged; fixed one section at a time, listed below.
  1. Hero: added one primary action, the selected brand's next unfinished step (e.g. "Upload performance data"),
     plus a real progress line ("Harborlight Voyages: 4 of 7 steps done"). Copy unchanged. Hero is now a keyed
     container (`.st-key-mi_hero`) so the button sits inside the card.
  2. Stats row: counts now follow the selected brand (they were all brands, unlike the rest of the app).
     Dropped the "Brands" tile (the sidebar already shows it). Zero reads "None yet" in muted Body 6 instead of a
     big lilac "0". Custom tiles (`.mi-stats`) in a grid: 4 across on desktop, 2 x 2 on narrow screens.
  3. Module cards: each card is a keyed container (`st-key-ov_mod_*`) with its button inside. Labels say what you
     get ("Find customer insights", "Plan a campaign", "Measure performance"), secondary style, so the hero keeps
     the only primary. Added a lilac status line from real data ("4 approved insights", "No performance data yet").
     Heading "The three modules" became "Modules". Cards stretch to equal height.
     Gotcha: Streamlit's `.stMarkdown p` rule beats a bare class; scope custom text classes as `.stMarkdown p.<class>`.
  4. Brands: replaced a full card plus seven badges per brand with one compact row (`st-key-ov_brand_*`): name,
     demo or own badge, category; a 4px lilac meter with "4 of 7 steps · Next: …"; "Switch to this brand"
     (current brand shows "Current workspace" instead of a button). Objective text left to the Brands page.
     Removed the unused `checklist` component. Heading "Saved brands" became "Brands". Covered by a smoke test.
  5. Recent analyses: now the selected brand's latest three, each a row with dataset name, date range, source badge,
     "Saved 18 Dec 2026" and the first line of the summary (fact placeholders rendered). Raw analysis IDs and raw
     timestamps removed. Badge key removed: every badge already spells out its meaning. Covered by a smoke test.
     Overview audit complete.
- Launch QA fixes (2026-12-18): skeleton loaders replace spinners; branded favicon (`assets/favicon.png`, plum tile with
  three lilac bars); Privacy and Terms pages plus a footer on every screen (copy states only what the code does);
  reduced motion also stops Streamlit's own animations; static landing page in `site/` (same tokens, Manrope,
  tagline reveal, FAQ, 404, meta and social tags, 1200 x 630 `og-image.png`).
