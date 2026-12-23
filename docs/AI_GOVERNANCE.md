# AI governance

The AI is decision support, not a calculator and not a decision maker.

## Division of labour

| Step | Who |
|---|---|
| Validate data, compute every KPI, statistic, forecast, model and projection | Python (`src/mi/analytics/`) |
| Build a fact table: id, label, value, display string | Python (`facts.py`, `decision_facts.py`) |
| Write observations, interpretations and recommendations citing fact IDs | OpenAI model, or the offline rule-based generator |
| Check every statement against the fact table | Python (`services.validate_recommendations`, `validate_briefing`) |
| Approve or reject, with a written note | A person |

## Recommendation schema (`models.Recommendation`)

Each recommendation has these fields:

- title
- **category**: descriptive / diagnostic / predictive / prescriptive
- **evidence type**: evidence / inference / hypothesis / projection
- observation
- evidence
- fact IDs
- interpretation
- recommended action
- expected impact
- assumptions
- confidence
- risks
- validation experiment
- success metric
- priority
- **approval status**: pending review / approved / rejected. It is stored with the reviewer's note and time.

## Validation rules

A recommendation is rejected, cannot be saved, and is listed with the reason if any of these hold:

1. It cites a fact ID that does not exist.
2. It writes any number outside a `{{fact_id}}` placeholder.
3. It cites no verified fact.
4. It uses causal or guarantee language ("caused by", "drove", "proves", "guarantee", ...).
5. It is a projection whose expected impact is not labelled as a projection (or as a learning).

Each rule has a test in `tests/test_v03_governance.py`. The offline generator itself was caught by rules 2 and 5
during development ("per 1,000 customers"; an unlabelled forecast impact) and was corrected. That shows the
validator is not a rubber stamp.

## Modes and labelling

| Mode | Trigger | Label shown | `ai_source` saved |
|---|---|---|---|
| OpenAI | `OPENAI_API_KEY` set | AI generated | `openai` |
| Offline demo | `MI_DEMO_AI=1`, no key | "Offline demo output (not AI)"; text starts with OFFLINE DEMO | `demo` |
| Unavailable | neither | AI buttons disabled with instructions; every calculation still works | none |

- No live OpenAI request was made while building v0.3. The live test (`tests/test_live_smoke.py`) is skipped unless `MI_RUN_LIVE_TESTS=1` and a key are set.
- Real-model behaviour is therefore **unverified**. The validator applies the same way to both sources.

## Prompt rules (`prompts.RECOMMENDATIONS`)

- Facts only, as placeholders, with no arithmetic.
- Funnel abandonment is never explained by a cause.
- Offer and channel comparisons are associations.
- The MMM is an educational prototype.
- Expected impact is a projection under assumptions.
- Every recommendation names a randomized test or holdout that would validate it.
- Never declare an experiment winner.

## Data boundaries

- The brand ID scopes every repository query. Bundle tests prove one brand's facts never include another's.
- The app holds one brand, the fictional Harborlight Voyages, and every dataset in it is synthetic. A test checks that no other brand is seeded.
- Untrusted user text is wrapped in `<untrusted_user_data>` and sanitized (see AI_PROMPTS_AND_EVALUATION.md).
