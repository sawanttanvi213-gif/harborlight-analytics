# Runbook: running and presenting the app like a senior analyst

A senior run means you check that the build is healthy before you show it, you know which data you are looking at,
and you can explain every number and its limits.

## 1. Open the project (1 minute)

```powershell
cd "C:\Users\sawan\OneDrive\Desktop\umd resume\Projects\harborlight_analytics"
code .
```

In VS Code use **Terminal → New Terminal** (PowerShell).

## 2. Activate the environment

```powershell
.\.venv\Scripts\Activate.ps1
python --version          # expect 3.10.x
```

If activation is blocked, run this once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

On a fresh machine, set up the environment first:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 3. Prove the build is healthy before demoing (about 90 seconds)

```powershell
python -m pytest -q
```

Expect the counts in [TEST_REPORT.md](TEST_REPORT.md). The full run takes about 15 minutes on a laptop, mostly the headless UI tests. The skipped test is the opt-in live OpenAI test. A failing test means you stop and fix
it, not demo around it.

Optionally, run the whole travel workflow headless against a separate database, so your real one is untouched:

```powershell
$env:MI_DB_PATH = "data/travel_demo.sqlite3"; python scripts/travel_demo_workflow.py; Remove-Item Env:MI_DB_PATH
```

Then confirm the dashboard numbers against the raw files (about 20 seconds):

```powershell
python scripts\verify_numbers.py
```

Expect `11 of 11 match.`

## 4. Choose the run mode deliberately

| Mode | Command | When to use it |
|---|---|---|
| Offline demo (recommended for interviews) | `$env:MI_DEMO_AI = "1"; streamlit run app.py` | No key, no cost, no network risk. AI-style output is labelled *Offline demo output (not AI)*. |
| Real OpenAI | Put `OPENAI_API_KEY=...` in `.env`, then `streamlit run app.py` | Only after you have tested it yourself. Do not claim live AI testing until a real request has worked. |
| Clean database | `$env:MI_DB_PATH = "data/interview.sqlite3"; $env:MI_DEMO_AI = "1"; streamlit run app.py` | A fresh copy with only the synthetic Harborlight data, for a screen share. |

The browser opens at http://localhost:8501. If that port is already in use (for example, an instance is already
running), add `--server.port 8502`. Stop the app with **Ctrl+C** in the terminal.

## 5. Pre-flight checklist (30 seconds)

- [ ] The sidebar says **AI status: Offline demo mode (no AI)**, or *OpenAI connected* if that is what you intend.
- [ ] The yellow **Synthetic demonstration** banner is at the top of the page.
- [ ] You opened **Forecast and budget** and **Summary and actions** once, so the models are fitted and cached
      (the first load takes up to a minute).
- [ ] The browser is zoomed to 100% and the sidebar is expanded.

## 6. Demo walkthrough (5 minutes)

The app is one story. Start on **Overview** and press **Next** at the bottom of each page. The strip at the top of
each page says which step you are on and what to look at.

1. **Overview (30 s).** Read the business question. "Revenue is up, conversion is slightly down; the rest of the
   walkthrough finds out where and for whom. The data is synthetic and the company is fictional."
2. **Customer research.** Load the fictional feedback, run the analysis, approve one insight. "Every insight cites the
   comments behind it, and nothing moves on until a person approves it."
3. **Campaign plan.** Generate a brief from the approved insight. "KPIs are chosen now so they can be measured later."
4. **Channel performance.** Dashboard, then **Year over year**: revenue +4.68%, conversion 2.49% vs 2.55% = −0.06 pp
   (note the leap-year adjustment and percentage points). Then **Customers**: first-time customers convert at 1.60%,
   returning at 4.79%, with the *No double counting* badge. **Offers**: read the loyalty comparability warning.
5. **Booking journey.** Overall conversion 2.49%; the largest drop is Start booking to Complete booking. Each friction
   card is a hypothesis with a test attached.
6. **Experiments → Results and decisions.** EXP-CABIN-COMPARE, *Saved experiment dataset*: +1.48 pp, interval −0.03 to
   +2.99 pp, p = 0.055. No winner is declared; only 86% of the planned sample was reached, so record *Continue to the
   planned sample size* with a reason.
7. **Forecast and budget.** Forecast tab: the holdout error and the chosen model. Budget scenarios: "these are what I
   would test, not proven incremental impact."
8. **Summary and actions.** Five questions on one page. Generate recommendations, approve one with a note.
9. **Report.** Download it. It carries the synthetic-data banner and lists the reviewed recommendations.

## 7. How a senior talks about it

- Separate **what the data shows** from **why it might be**: "associated with", never "caused by", unless the test was
  randomized.
- Lead with the decision and the uncertainty: "the interval includes zero and we are short of the planned sample, so we continue to plan, not extend for significance."
- Volunteer the limits before you are asked:
  - the data is synthetic
  - the comparisons are observational
  - there are no margin or cancellation data
  - the funnel counts visits, not people
  - no live OpenAI test has been run
- When asked "how do you know it's right?", say: unit tests with known answers, files that reconcile, and AI that
  cannot write numbers.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `streamlit` is not recognized | The environment isn't active: run `.\.venv\Scripts\Activate.ps1`, or use `python -m streamlit run app.py`. |
| Port 8501 is busy | Add `--server.port 8502`, or close the other terminal running Streamlit. |
| A page shows old behaviour after editing code | Press **R** in the browser, or restart with Ctrl+C and run it again. |
| AI buttons are disabled | No key and no demo mode. Set `$env:MI_DEMO_AI = "1"`. |
| Summary and actions shows a loading skeleton for a long time | The first run fits the forecast and the MMM (up to a minute). Later loads are cached until the server restarts. |
| You want a clean slate | Point `MI_DB_PATH` at a new file name. The new file is created with the synthetic data already loaded. |
