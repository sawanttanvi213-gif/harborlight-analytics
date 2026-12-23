# Test report (v0.4.2 Harborlight Analytics, 2026-12-21)

## v0.4.2 layout pass

| Run | Passed | Failed | Skipped | Command |
|---|---|---|---|---|
| Full suite | 213 | 0 | 1 | `python -m pytest -q` (405 s, no test files changed) |

Also checked: all nine pages render headlessly with no exceptions (AppTest, fresh database, offline mode); at
390px no page scrolls sideways (document width 387px on every page). Not run: Hallmark's sloplint and capture
scripts (Node.js is not installed on this machine).

## v0.4.1 design pass

| Run | Passed | Failed | Skipped | Command |
|---|---|---|---|---|
| Full suite after the design changes | **213** | 0 | 1 | `python -m pytest -q` (343 s) |
| Independent number check | 11 of 11 match | 0 | — | `python scripts\verify_numbers.py` |

Browser checks (in-app Chromium pane, http://localhost:8502):

- 1280 × 800: Overview hero with text gradient, primary action under it, numbers and question card; Summary and
  actions page with the restyled question headings. No exceptions.
- 390 × 844: no horizontal overflow (page width 390 px); "Start the walkthrough" visible on the first screen.
- Keyboard: Tab shows the "Skip to content" link; Enter moves focus to the page content.
- Fixed during these checks: the skip link stayed off screen inside Streamlit's container; the primary action was
  below the first screen.

Not verified for v0.4.1: every page at 390 px (Overview only); prefers-reduced-motion in a real browser setting;
contrast measured with a tool (checked by eye only).

---

## v0.4.0 (2026-12-21)

Environment: Windows 11, Python 3.10.5, fresh `.venv` created from `requirements.txt` in the new folder.

## v0.4.0 results (this folder)

| Run | Passed | Failed | Skipped | Command |
|---|---|---|---|---|
| Full suite, fresh venv, no `.sqlite3` files copied | **213** | 0 | 1 | `python -m pytest -q` (421 s) |
| UI tests rerun after the scroll-to-top change | 25 | 0 | 0 | `pytest tests/test_app_smoke.py tests/test_decision_ui.py tests/test_analytics_ui.py tests/test_v031_final.py` |
| Independent number check | 11 of 11 match | 0 | — | `python scripts\verify_numbers.py` |
| Headless offline workflow | completed, 0 rejected statements | — | — | `python scripts\travel_demo_workflow.py` |

The skipped test is the opt-in live OpenAI test. The count is lower than v0.3.1 (223) because tests for removed
features were deleted (brand metrics, brand switching, demo-database isolation, guided demo paths) and new ones added
(single-brand seeding, short Overview, Back / Next order, walkthrough definition).

Browser checks (in-app Chromium pane, http://localhost:8502, fresh database):

- Desktop: Overview shows the question, four numbers and the eight steps. "Start the walkthrough" and then Next on
  every page reached all eight pages in order. Each page had no exceptions, showed the synthetic banner, opened at
  the top, and showed no Tananyarns or Tantasticc text.
- Mobile 375 × 812: Overview text and numbers stack and wrap; the walkthrough starts; Back and Next stack at the
  bottom of the page.
- Fixed during these checks: a new page opened scrolled to where the previous page ended; leftover brand lookups on
  the Experiments page.

Not verified for v0.4.0: real OpenAI output; browsers other than Chromium; every tab on every page at 375 px (only
Overview and Customer research were checked on mobile); screen readers.

---

# Earlier history (v0.3.1, other folder)


Environment: Windows 11, Python 3.10.5, Streamlit 1.65.0, pandas 2.3.3, NumPy 2.2.6, scikit-learn 1.7.2,
SciPy 1.15.3, pytest 9.2.0.

## Results, reported separately

| Run | Passed | Failed | Skipped | Command |
|---|---|---|---|---|
| **v0.3.1 final** full suite, project folder (adds the 8-step demo path, analytics levels, reviewed recommendations in Reports) | **223** | 0 | 1 | `python -m pytest -q` (151 s) |
| v0.3.1 final: UI and report tests rerun after the Reports `$` display fix | 30 | 0 | 0 | `pytest tests/test_app_smoke.py tests/test_decision_ui.py tests/test_v031_final.py tests/test_analytics_ui.py` |
| v0.3.1 full suite before the final additions | 220 | 0 | 1 | `python -m pytest -q` (149 s) |
| v0.3.1 UI tests rerun after two final column-label edits | 17 | 0 | 0 | `pytest tests/test_decision_ui.py tests/test_app_smoke.py` |
| v0.3.1 independent number check | 11 of 11 match | 0 | — | `python scripts\verify_numbers.py` |
| v0.3.0 full suite, project folder | 209 | 0 | 1 | `python -m pytest -q` (181 s) |
| v0.3.0 full suite, fresh install (new venv from `requirements.txt`, clean copy with no `.sqlite3` files). **Not repeated for v0.3.1** | 209 | 0 | 1 | same (190 s) |
| Baseline before v0.3 work | 161 | 0 | 1 | same |
| Independent number check | 11 of 11 match | 0 | — | `python scripts\verify_numbers.py` |

**Skipped:** `tests/test_live_smoke.py`, the live OpenAI request. It needs `MI_RUN_LIVE_TESTS=1` and an API key and
was **not run**.

## Coverage by area (new in v0.3 marked ★)

| Area | Test files | What is checked |
|---|---|---|
| ★ Revenue simulator | `test_v03_analytics.py` | baseline reconciles with source files; zero levers project zero; waterfall sums to total; eligible-population math; overall and step levers refused together; scenario scaling; break-even identity; discount cost; pp units |
| ★ Periods | `test_v03_analytics.py` | LMDI reconciles exactly; segments sum to total; pp for rates; MoM month lengths; partial-period status; ROAS only for paid channels |
| ★ Forecasting | `test_v03_analytics.py` | chronological split; no same-week leakage; selected model beats naive on validation or is naive; intervals contain the forecast and widen |
| ★ MMM | `test_v03_analytics.py` | reproducible synthetic data; adstock and Hill behaviour; recovery with true transforms (total media within 15%, each channel within 50%); decomposition adds up; minimum weeks enforced |
| ★ Optimizer | `test_v03_analytics.py` | budget, bounds and locks respected; never worse than current on the model; refuses bad inputs and a failed gate; extrapolation warning |
| ★ Experiment design | `test_v03_analytics.py` | sample size matches the textbook value (3,841 per arm); power is about 80% at the planned n; duration; invalid inputs; inconclusive wording |
| ★ Funnel, customers, offers | `test_v03_analytics.py` | absolute vs relative loss; Loyalty compared only within returning customers; cohort retention excludes censored cohorts; repeat rate |
| ★ AI governance | `test_v03_governance.py` | valid recommendation accepted as pending; five rejection rules; offline output labelled and grounded; no-key failure message |
| ★ Persistence and migration | `test_v03_governance.py` | recommendation review persisted and brand-scoped; decision audit trail; new decision set and legacy labels; plan fields; v2 → v3 migration keeps data |
| ★ UI (AppTest, real app, no browser) | `test_decision_ui.py`, `test_app_smoke.py`, `test_analytics_ui.py` | demo uses the isolated DB with one brand; banner shown; Executive Overview answers five questions; every Decision Lab tab renders with metrics; recommendations generate and wait for review; exiting restores three brands; main DB untouched; every page renders |
| ★ v0.3.1 journeys, CAC, scenarios, rename | `test_v031_journeys.py` (11) | clickstream reproducible; sessions, exits and moves reconcile; whole bad sessions excluded; missing columns blocked; channel CAC sums to blended and is n/a for owned channels; scenarios flag extrapolation and show saturation; demo loads the clickstream for the travel brand only; old databases rename only the built-in demo brand |
| ★ Number verification | `test_verify_numbers.py` | app facts equal a plain-pandas recomputation from raw CSVs |
| v0.1–v0.2 (unchanged, still passing) | the other test files | KPIs, validation, YoY, cohorts, funnel, A/B statistics, offers, regression, brand isolation, AI transport (mocked), prompt injection, end-to-end workflow |

## Manual browser checks (in-app Chromium pane)

| Check | Result |
|---|---|
| Overview → Start the interview demo → Executive Overview, desktop width (about 1024 px) | Rendered. Numbers match the verified facts |
| All eight Decision Lab tabs | No exceptions, no stack traces |
| Mobile emulation 375 × 812 | No horizontal overflow; tabs wrap; recommendations readable |
| Generate recommendations (offline) | Five recommendations, all labelled "Offline demo output (not AI)" and "Waiting for review" |
| Bugs found and fixed during these checks | Dollar amounts rendered as LaTeX; duplicated "(synthetic, fictional)" labels; conversion change shown 100× too large; optimizer column labels did not match the table |

v0.3.1 final browser walkthrough (desktop): all 8 steps of the main interview demo opened with the synthetic banner,
no exceptions, no "Wavecrest" and no Tananyarns or Tantasticc data; five offline recommendations generated, one approved
with a note, saved to the demo SQLite database with its cited fact values, and shown as APPROVED with the hypothesis and
values on the Reports page. Fixed during this walkthrough: dollar amounts on the Reports page rendered as LaTeX.

v0.3.1 browser checks (desktop and 375 px): the interview demo shows the Harborlight banner and brand; the Executive
Overview numbers are unchanged; Customer Journeys session section, GrowthPilot CAC table and the exploratory scenario
comparison render with no exceptions; no horizontal overflow on mobile; no "Wavecrest" text on the pages checked.

## Unverified

- Real OpenAI output quality and live API behaviour.
- Browsers other than Chromium; widths other than about 1024 px and 375 px; screen readers.
- Performance with large uploaded files. The first Decision Lab load takes about 30–60 seconds, then it is cached.

## Acceptance checklist

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Audit, backup, baseline | Done | Backup zip and DB copy; baseline 161 passed. Harborlight copy found and left untouched |
| 2 | Revenue impact simulator | Done | Revenue impact tab; scenario tests |
| 3 | Predictive analytics with baselines and no leakage | Done | Forecast tab; forecasting tests |
| 4 | Educational MMM, clearly labelled | Done | MMM tab; MMM tests; MODEL_METHODOLOGY section 3 |
| 5 | Budget optimizer with constraints and gating | Done | Optimizer tab; optimizer tests |
| 6 | Funnel segmentation, absolute vs relative, no causal claims | Done; device unsupported (not in data) | Funnel opportunities tab |
| 7 | Customers and offers, fair Loyalty comparison | Done; channel CAC deliberately not shown | Customers and offers tab |
| 8 | Periods YoY/MoM/WoW/custom with exact drivers | Done | Periods tab; period tests |
| 9 | Experiment lifecycle, no auto-winner, audit trail | Done | Experiment Library; governance tests |
| 10 | AI recommendations: 12 fields, validated, offline labelled | Done; live AI unverified | Recommendations tab; governance tests |
| 11 | Executive dashboard (five questions) | Done | Executive Overview; UI test |
| 12 | UI consistency, responsive, no stack traces | Done at the two widths checked | Browser checks |
| 13 | One-click interview demo, isolated DB, three paths, synthetic badge | Done | Overview; UI tests |
| 14 | Data quality and one source of truth | Done | `compute_decision_pack`; `verify_numbers.py` |
| 15 | Testing, fresh install, independent verification | Done | This report |
| 16 | Documentation | Done | `docs/` |
| 17 | Clean ZIP without secrets or personal databases | Done | see the final delivery note |
