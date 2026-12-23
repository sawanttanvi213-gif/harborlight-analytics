# Changelog

## 0.5.0 (2026-12-21): analyst workspace, light analytic look (Hallmark redesign, app screens)

For a senior marketing analyst. Nothing removed: every page, calculation, label and test hook is kept.

- Look: light analytic theme (Hallmark Ink): white paper, black ink, one teal for action and selection, Epilogue.
  Figures on a ruled line instead of cards; tabs as an underline row; no gradients. Charts use the validated light
  palette with quieter gridlines. Theme values in `src/mi/ui/theme.py`; Streamlit base switched to light.
- Navigation: the sidebar groups pages by task (Analyze, Test, Plan, Report). A Guided tour switch brings back the
  numbered eight-step walkthrough; Back and Next stay on every page in both modes.
- Depth: in the workspace, analysis disclosures (details, filters, diagnostics, method notes) open by default;
  editing forms, uploads and settings stay folded.
- Shared filters: on Channel performance, the date range, channel, campaign, customer type and offer type filters
  share one selection across the Year over year, Customers and Offers views.
- Overview: "Open channel performance" is the primary action; "Take the guided tour" switches the tour on.

## 0.4.2 (2026-12-21): calmer layout (Hallmark redesign, app screens)

Less on each screen; nothing removed. Every step page now follows one template: step number, title and question;
one highlighted sentence computed from the data; at most four numbers; one chart; then folded sections for
filters, details (tables, extra charts, downloads, method notes) and warnings.

- Overview: one start button; the eight steps and "About this project" are folded.
- Customer research: Insights tab first; dataset picker hidden when there is only one; upload folded.
- Campaign plan: three open brief fields, brand settings folded; the plan shows the core message and two concept
  cards, the rest folded; the score chart comes before the score table.
- Channel performance: 8 tabs cut to 5 (Year over year, Channels, Customers, Offers, More tools).
- Booking journey: Funnel and Session paths tabs; the top two friction points shown, the rest folded.
- Experiments: one "95% interval" figure; test settings, both arms and the stopping rule folded.
- Forecast and budget: 5 tabs cut to 4; the response curve model sits under Budget scenarios; settings folded.
- Summary: secondary charts folded. Report: three counts and the download first, the full report folded.
- Style (Hallmark floor): every colour and font through :root tokens; overflow-x: clip; focus rings on tabs,
  inputs and disclosures; no uppercase tracked labels; no middle-dot meta strings; no entrance animation;
  expanders are disclosure rows, not cards; the accent marks only the primary action, selection and state.
  The DesignSkill.md palette and type are kept as the brand; Hallmark governs structure and the floor.

## 0.4.1 (2026-12-21): design system pass

Applied the landing-page-design document (Part B visual system) to the app.

- Every background and surface now comes from the approved dark list (#131209, #181818, #1F1F1F, #272727, #313131).
  Plum, lilac and butter remain as accents only: text, borders, badges, primary buttons and charts. The sidebar,
  selected navigation and tabs are no longer plum tinted; the selected item keeps a lilac border.
- Overview hero: the heading uses the left to right text gradient (#FFFFFF to #9B9B9B) with a meaningful line break,
  heading and subheading capped at 680px, and the primary action ("Start the walkthrough") sits directly under it so
  it is on the first screen at 390px. The same action is repeated after the step list.
- The pieces added in 0.4.0 now use the named text styles, spacing tokens and Tailwind radii: the question card (no
  longer a one sided border), the step list, the step strip, the five question headings and the synthetic data banner
  (now a dark surface with butter text instead of a light yellow background).
- Metric values use Heading 5 (Heading 6 on mobile) instead of a fluid size.
- Spinners replaced with skeleton loaders shaped like the result (Overview numbers, forecast, recommendations).
- Skip to content link for keyboard users.
- Copy: 54 interface strings reworded to remove hyphens ("first time", "year over year", "drop off" and so on).
  Statistical names (z-test, p-value, Durbin-Watson) are kept as they are.
- Removed unused v0.3 Overview styles.

## 0.4.0 (2026-12-21): Harborlight Analytics

A simpler, single-brand version in a new folder (`harborlight_analytics`). The v0.3.1 project is left unchanged.

- **One brand.** Only the fictional Harborlight Voyages remains. The personal brand profiles, their sample files,
  the Brand metrics tab (inquiry and content metrics), the Brands page, the brand switcher and the separate demo
  database are removed. A fresh database is created with Harborlight and all its synthetic data already loaded.
- **Shorter Overview.** The business question, four headline numbers (revenue, bookings, booking conversion, average
  booking value, each vs last year), the eight-step route and one "Start the walkthrough" button. Project notes sit
  in a collapsed "About this project" expander. The three guided demo paths are gone.
- **One story to follow.** The sidebar lists the pages in story order with plain names (1. Customer research …
  8. Report). Each page opens with the question it answers, a strip that says which step you are on and what to look
  at, and ends with Back and Next buttons.
- **Regrouped, not removed.** Decision Lab is now "Forecast and budget" with five tabs; Periods and drivers, Funnel
  opportunities and Customers and offers sit together under "More analysis". Recommendations moved to "Summary and
  actions" (formerly Executive Overview). GrowthPilot's Data tab moved last, since the data is preloaded.
  Experiments opens on Results and decisions.
- Docs rewritten for the new structure: README, RUNBOOK, INTERVIEW_GUIDE. The old landing page (`site/`) and
  screenshots described the multi-brand app and were not carried over.
- Tests: removed tests for removed features (brand metrics, brand switching, demo database isolation, guided paths);
  added tests for single-brand seeding, the short Overview, the Back / Next order and the walkthrough definition.

## 0.3.1 (2026-12-18)

- The fictional travel brand is now **Harborlight Voyages (fictional)** everywhere: code, data labels, docs, tests and the demo database. Existing databases are migrated by renaming only the built-in demo brand row; brands you created are never touched.
- **Customer Journeys: session paths and time on page.** A new session-level clickstream (one row per page view, a 2025 synthetic sample of 4,000 sessions) shows page dwell, exits and exit rate, the most common paths, page-to-page moves including back-navigation, and dwell for completed vs not-completed sessions. Whole sessions with gaps or contradictions are excluded and reported. Uploads use the same format. Exits show where visitors left, never why.
- **GrowthPilot AI > Customers: CAC by channel** next to blended CAC. It is cost per *attributed* new customer, not a causal acquisition cost.
- **Budget optimizer: budget scenario comparison** (current split, optimizer proposal, scaled split, even split). Labelled exploratory: modeled on the synthetic MMM's curves, not measured incremental impact. Scenarios above the highest observed weekly spend are flagged.
- **Main interview demo (8 steps)** as the first guided path: research insights, campaign brief, channel performance and YoY, funnel and friction, offers and cohorts, A/B results, forecast and response curves, budget scenarios and a reviewed recommendation.
- Executive Overview labels each question **Descriptive, Predictive or Prescriptive**.
- **Reports** now include recommendations with their review status, reviewer note, the hypothesis (marked not proven) and the cited fact values, snapshotted when the recommendation was generated.
- Recommendation detail shows the interpretation as a **hypothesis (not proven)**.
- Reports page no longer renders dollar amounts as LaTeX formulas (the downloaded Markdown is unchanged).
- 14 new tests (`tests/test_v031_journeys.py`, `tests/test_v031_final.py`).

## 0.3.0 (2026-12-18)

- **Executive Overview**: answers five questions (what happened, associated factors, what's next, actions, financial impact) from one shared decision pack.
- **Decision Lab** with eight tabs:
  - Revenue impact simulator: levers in pp and %, eligible populations, sequential waterfall, scenarios, break-even, sensitivity.
  - Weekly forecast: seasonal naive vs ridge vs gradient boosting, chronological split, time-series CV, WAPE, empirical intervals with reported coverage, importance, residuals.
  - Educational MMM: adstock, saturation, controls, regularized non-negative fit, holdout, bootstrap, VIF, Durbin-Watson, sensitivity, the four ROAS concepts, ground-truth calibration check.
  - Budget optimizer: bounds, locks, three objectives, extrapolation warnings, sensitivity, disabled when the MMM gate fails.
  - Periods and drivers: YoY, MoM, WoW, custom; partial-period notes; exact LMDI and segment decomposition.
  - Funnel opportunities: absolute vs relative loss, revenue per pp, segmentation by customer type, channel, campaign and offer.
  - Customers and offers: repeat rate, censoring-safe cohort retention, blended spend per new customer, eligibility, Loyalty compared within returning customers.
  - Validated recommendations with human review.
- **Experiment lifecycle**:
  - sample-size, power and duration calculator; plans saved with a stopping rule and practical threshold
  - plan check against results
  - new decision set (roll out, do not roll out, continue to plan, redesign and rerun, inconclusive) with a required reason and an audit trail
  - inconclusive wording that never suggests extending for significance
- **AI recommendations**: 12-field schema with category and evidence type; validation rejects raw numbers, unknown facts, missing evidence, causal language and unlabelled projections; offline generator labelled separately.
- **Interview demo**: one click, isolated demo database with only the fictional brand, a persistent synthetic-data banner, and three guided paths (90-second, 5-minute, 15-minute).
- **Data**:
  - journey file gains `campaign_id`
  - new synthetic MMM series and ground-truth files
  - scenario baseline derives gross value as net plus discount
  - negative currency displays as -$x
- **Verification**: `scripts/verify_numbers.py` independently recomputes headline numbers; 48 new tests.
- **Dependencies**: scikit-learn and SciPy. Schema version 3 (additive).

## 0.2.0 (2026-12-18)

Added (all demo data is synthetic and fictional):
- Fictional travel case "Harborlight Voyages (fictional)": five reconciled synthetic CSVs for 2024-2025, plus a data dictionary (`src/mi/travel_data.py`, `docs/DATA_DICTIONARY.md`).
- GrowthPilot tabs:
  - Year over year: equivalent windows, leap-year handling, pp changes, filters.
  - Customers: first-time vs returning, no double counting.
  - Offers: Wilson intervals plus comparability warnings.
  - Response model: exploratory OLS with chronological holdout, backtest, HAC errors and leakage blocking.
  - Brand metrics: Tananyarns inquiries, Tantasticc content.
- Customer Journeys page: six-stage funnel, drop-offs, friction points labelled as hypotheses, segment comparison.
- Experiment Library "Results and decisions":
  - Wilson and Newcombe intervals; z-test or Fisher's exact test; SRM check; no automatic winner.
  - Human decisions stored in SQLite.
- AI analytics briefing: facts with IDs, placeholder-only numbers, validator that rejects untraced numbers and unknown IDs, human review before saving. Offline demo generator (labelled not AI).
- Overview interview demo (8 steps); `scripts/travel_demo_workflow.py`; `docs/INTERVIEW_GUIDE.md`.
- 73 new tests (161 passed, 1 skipped live test).

Changed:
- Additive SQLite migration to schema v2: new tables analytics_datasets, experiment_results, ai_briefings; new columns. Existing rows are preserved.
- Performance CSV validation accepts customer_type, offer_type, promotion_active, discount_cost and the `bookings` alias. The duplicate key now includes those dimensions.
- Responsive fixes: tabs wrap, KPI cards wrap, long chart titles wrap, `$` amounts escaped in markdown.

No new dependencies.
