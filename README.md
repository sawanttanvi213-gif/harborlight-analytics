# Harborlight Analytics

A Streamlit workspace for a senior marketing analyst: customer research, campaign planning, channel and funnel
analysis, A/B test reads, forecasting, budget scenarios and a reviewed report, in one guided flow.

**The business question:** *Which channels and offers are associated with higher cruise booking conversion among
first-time and returning customers, and how can we prioritize opportunities to improve revenue?*

Stack: Python, Streamlit, pandas, NumPy, scikit-learn, SciPy, Plotly, SQLite, Pydantic, Pytest. OpenAI is optional;
the app runs fully offline without a key.

**Try it live:** [harborlight-analytics-glxwz45xoqjncwsmkxepta.streamlit.app](https://harborlight-analytics-glxwz45xoqjncwsmkxepta.streamlit.app/) (it may take a minute to wake up if nobody has opened it recently).

A 21-page visual guide to every screen is in [docs/Harborlight_Visual_Guide.pdf](docs/Harborlight_Visual_Guide.pdf).

*About the data:* Harborlight Voyages is a fictional cruise line and its data is simulated. It is not affiliated with
any real cruise line, travel company or entertainment company.

## Run it (Windows PowerShell)

```powershell
cd "path\to\harborlight_analytics"
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:MI_DEMO_AI = "1"            # offline mode: no API key, no cost
python -m streamlit run app.py
```

The database (`data/marketing_intel.sqlite3`) is created on first launch, with Harborlight Voyages and its
data already loaded. There is nothing to set up inside the app.

## How the app is organised

The sidebar is the story, in order. Every page starts with the question it answers and ends with **Back** and
**Next** buttons, so you can follow it top to bottom.

| Step | Page | Question it answers |
|---|---|---|
| Start here | Overview | The business question, four headline numbers, the route |
| 1 | Customer research | What do travellers say gets in their way? |
| 2 | Campaign plan | What campaign follows from the approved insights? |
| 3 | Channel performance | Which channels and periods drove revenue and bookings? |
| 4 | Booking journey | Where in the booking funnel do visitors leave? |
| 5 | Experiments | What did the A/B tests show, and what did a person decide? |
| 6 | Forecast and budget | What is likely next, and which budget scenarios are worth testing? |
| 7 | Summary and actions | Five questions answered on one page, plus reviewed recommendations |
| 8 | Report | A downloadable report of everything above |

More detail (tables, alternative models, data uploads) sits in tabs and expanders on each page, not on the Overview.

## What to trust, and how much

- **Python calculates every number.** The AI layer (or the offline rule-based stand-in) writes text only, and may
  cite numbers only through fact IDs. Sentences with untraced numbers are rejected before anyone sees them.
- **Associations, not causes.** Channel, offer and funnel comparisons are observational. Only the randomized A/B
  tests support causal statements, and the app never declares a winner: a person decides and writes why.
- **Models are exploratory.** The forecast is checked on held-out weeks. The response model and budget scenarios are
  illustrations of method on simulated data, not measured incremental impact.
- **Nothing here is a real business result.**

## Verify before you present

```powershell
python -m pytest -q
python scripts\verify_numbers.py      # recomputes 11 headline numbers independently
```

Run the full offline workflow without the UI:

```powershell
$env:MI_DB_PATH = "data/travel_demo.sqlite3"; $env:MI_DEMO_AI = "1"; python scripts\travel_demo_workflow.py
```

## Run modes

| Mode | Setup | What you get |
|---|---|---|
| Offline (recommended) | `MI_DEMO_AI=1` | Everything works. Generated text is labelled *Rule-based (not AI)* |
| With OpenAI | `OPENAI_API_KEY` in env, `.env` or Streamlit secrets | Model-written summaries, still checked against the fact table |
| Neither | nothing | All calculations, charts and reviews work; AI buttons explain how to enable them |

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `MI_DEMO_AI` | 0 | Offline labelled generators when no key is set |
| `MI_DB_PATH` | `data/marketing_intel.sqlite3` | Database location |
| `OPENAI_API_KEY` | none | Optional. Never logged or sent in prompts |
| `OPENAI_MODEL` | `gpt-4o-mini` | Any chat-completions model with JSON mode |
| `MI_MAX_OUTPUT_TOKENS` / `MI_MAX_INPUT_CHARS` | 3000 / 24000 | Cost and size guards |

## Project layout

```
app.py                  Entry point: theme, story-order navigation, Back / Next
src/mi/story.py         The walkthrough: page order, labels, the question each page answers
src/mi/pages/           One module per page
src/mi/analytics/       Deterministic calculations (YoY, funnel, cohorts, offers, A/B, forecast, MMM, scenarios)
src/mi/ai/              Prompts, fact-ID validation, offline generators
src/mi/travel_data.py   The seeded simulator that writes the Harborlight data files
src/mi/db.py, repositories.py   SQLite schema and brand-scoped data access
scripts/                verify_numbers.py, travel_demo_workflow.py
tests/                  Unit, integration and headless UI tests (no network)
docs/                   Runbook, methods, governance, limitations, test report
```

Docs: [Runbook](docs/RUNBOOK.md) ·
[Model methodology](docs/MODEL_METHODOLOGY.md) · [Statistical methods](docs/STATISTICAL_METHODS.md) ·
[AI governance](docs/AI_GOVERNANCE.md) · [Data dictionary](docs/DATA_DICTIONARY.md) ·
[Limitations](docs/LIMITATIONS.md) · [Test report](docs/TEST_REPORT.md) · [Changelog](CHANGELOG.md)

## Deployment

Live on Streamlit Community Cloud at <https://harborlight-analytics-glxwz45xoqjncwsmkxepta.streamlit.app/>. It runs from
the `main` branch with `MI_DEMO_AI = "1"` under *Settings → Secrets*, and redeploys on every push. The
container filesystem is ephemeral, so the SQLite file resets on redeploy, which is fine for this simulated data. There
is no authentication: do not load real customer data into a public deployment.
