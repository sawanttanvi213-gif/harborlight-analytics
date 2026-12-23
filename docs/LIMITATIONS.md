# Verification status, known limitations and future work

## What was actually run in this build

| Item | Status |
|---|---|
| Test suite: `python -m pytest -q` | **Run: 81 passed, 1 skipped** (the skipped one is the opt-in live API test) |
| Every page renders (headless, Streamlit `AppTest`) | Run, no exceptions |
| UI flows via `AppTest`: load sample research → run engine → approve; load synthetic data → save → dashboard → analysis → save; flawed-file warnings; no-key behaviour | Run, passing |
| Real Streamlit server boot (`/_stcore/health`, `/`) | Run, HTTP 200 |
| Screenshots in `docs/screenshots/` | Real captures from headless Chrome of the running app, **in offline demo mode with synthetic data** |
| OpenAI transport (JSON mode, token cap, error mapping, usage logging) | Run against a **mocked SDK client** |

## What was NOT verified

- **No real OpenAI request was made.** No API key was available, so the live smoke test was never executed. The code path
  is tested with a mocked SDK; real-model behaviour (output quality, whether a given model accepts
  `max_completion_tokens` + JSON mode, latency, cost) is unverified. If your model rejects a parameter, the error is shown
  as an "AI service returned an error" message; adjust `OPENAI_MODEL`.
- The screenshots show demo-mode output (keyword counting and templates), so the insights shown there are deliberately
  simplistic. They are not representative of real AI synthesis quality.
- Docker / Streamlit Community Cloud deployment instructions are documented but untested.
- Browser coverage: only headless Chrome at 1400 px and 400 px widths. Mobile layout is "reasonable", not polished.
- The Google Fonts import (Inter, Fraunces) needs internet access; offline it falls back to system fonts.
- The `test_no_api_key…` UI test assumes no `OPENAI_API_KEY` or `.env` key on the machine running it.

## v0.3 status (see TEST_REPORT.md for exact counts)
- Tests run: 223 passed, 1 skipped (the live OpenAI test). A fresh install into a new virtual environment with a fresh database was also run.
- `scripts/verify_numbers.py` recomputes 11 headline numbers from the raw CSVs with plain pandas: all match.
- Browser: checked in the in-app Chromium pane at about 1024 px and at 375 px (mobile emulation). No horizontal overflow, no exceptions on any Decision Lab tab. Other browsers were not tested.
- **MMM:** educational prototype on a separate synthetic 156-week series. Cross-validated transforms overstate Affiliate iROAS about 2× (16.0 vs a true 7.2), and the bootstrap range does not cover the truth because it holds the transforms fixed. Nothing in it is causal proof.
- **Optimizer:** only as good as the MMM. It is disabled when the quality gate fails, and it warns when a proposal goes beyond observed spend or has under 10% historical support.
- **Forecasts:** 105 weekly points means one repeat of each season. Intervals are empirical; coverage on 12 test weeks is 75–83%.
- **Simulator:** contribution uses an assumed margin (no cost data). Discount volume response is an explicit assumption (default 0). Projections are not outcomes.
- **Funnel:** device type is not in the data, so device segmentation is unavailable rather than estimated. Funnel counts are visits, not unique people.
- **CAC:** blended CAC (all spend ÷ new customers) plus, since v0.3.1, CAC by channel using new customers as attributed in the campaign file (last touch in the synthetic data). Channel CAC is cost per attributed new customer, not a causal acquisition cost; owned channels have none.
- **Session clickstream (v0.3.1):** a separate synthetic sample of 4,000 sessions, not linked to the weekly funnel, so the two do not reconcile row for row. Dwell is synthetic. Paths, dwell and exits are descriptive: they show where visitors leave, never why.
- **Budget scenarios (v0.3.1):** exploratory comparisons on the MMM's curves (media bookings only). Not measured incremental impact; scenarios above observed spend are extrapolations and are flagged.
- **Offers:** compared within eligible populations, but still observational (selection bias).
- **AI:** no live OpenAI request has been made. The validator and offline generator are tested; real-model output quality is unverified.
- **First load:** about 30–60 seconds (forecast and MMM), then cached per server process.

## v0.2 analytics status
- Tests: 161 passed, 1 skipped (the live OpenAI test, which was never run). No live OpenAI request has been verified.
- Travel data is synthetic and fictional. Offer and channel comparisons are observational.
- The response model is exploratory OLS, not a validated marketing mix model. Coefficients are associations.
- Funnel counts are visits, not unique people.
- Visual check: one desktop browser pane width (about 1200 px) only.

## Known limitations

**Product**
- No authentication, users or permissions; single shared database. Do not put real customer data on a public deployment.
- SQLite file only; ephemeral on most free hosts.
- Research rows are stored as uploaded. Remove names and contact details first; the app does not detect PII.
- Insight synthesis is one pass over up to 150 rows (cost cap). Larger files are truncated with a warning.
- No deletion/archiving UI for brands, campaigns or datasets; no versioning of edited campaign text beyond the latest.
- Evaluation scores for a concept are not invalidated automatically when its text is revised (a note tells the user).
- Experiment results are analysed (intervals, z/Fisher, SRM) but there is no power calculator yet.
- Channel-level ROAS eligibility is keyword-based by default; unusual channel names need manual selection.
- Weekly trends do not adjust for seasonality; the "second half vs first half" fact is purely descriptive.
- Date-range filter does not support comparing two periods side by side.

**AI**
- Number grounding catches literal performance numbers (currency, %, multiples, decimals, 3+ digit numbers). Qualitative
  claims ("Email performed best") are not machine-verified against the data; the user sees the cited fact values beside them.
- Injection detection is pattern-based; a novel phrasing could pass. The structural defence (data in a delimited block,
  output schema-validated, nothing executed) limits impact, but no prompt-injection defence is absolute.
- Only one provider (OpenAI chat completions) is supported.

**Data**
- All sample data is synthetic. The synthetic performance set (fictional e-commerce, 90 days, 7 campaigns, seed
  `20261217`) is used only as a test fixture. The fictional feedback file contains invented comments, not real customers.

## Future enhancements

1. Run a fixed human-reviewed evaluation set against a live model whenever prompts or models change.
2. Authentication + per-user workspaces; Postgres option.
3. Experiment results module: upload variant data, simple significance/interval estimates, automatic "validated / not validated" learning status.
4. PII scrubbing for uploaded research; CSV/XLSX/PDF transcript ingestion.
5. Period-over-period comparison, cohort/new-vs-returning views, cost and margin inputs for contribution-margin analysis.
6. Direct connectors (Instagram insights, Shopify, GA4) instead of CSV exports.
7. Campaign version history and approval comments.
8. Stream AI responses; background jobs for large research sets.
