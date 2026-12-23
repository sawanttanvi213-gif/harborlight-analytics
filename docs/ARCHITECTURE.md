# Architecture

## Layers

```
 Streamlit pages (src/mi/pages)  ──►  services (src/mi/ai/services.py, analytics/, reporting.py)
        │                                   │                    │
        │                                   ▼                    ▼
   UI components/theme              AIClient (OpenAI)     Deterministic KPI engine
                                         │
                                         ▼
                                Repository (SQLite)  ◄── shared by all three modules
```

- **Pages** only handle input/output and call services. They contain no SQL and no metric math.
- **Services** hold the rules: sanitising input, calling the model, then *checking the output against ground truth*.
- **AIClient** is the only code that talks to OpenAI. Its transport is injectable, so tests never touch the network.
- **KPI engine** is pure pandas: no AI is involved in any number.
- **Repository** is the only code that touches SQLite and always scopes by `brand_id`.

## Shared data model and IDs

Every cross-module record has a persistent prefixed ID, which is what makes traceability real rather than simulated.

| Prefix | Record | Created by | Links to |
|---|---|---|---|
| `brd_` | Brand | Brands | root of everything |
| `rds_` | Research dataset (citable rows `R001…`) | ConsumerMind | brand |
| `ins_` | Insight (status: proposed / approved / rejected; evidence type) | ConsumerMind | dataset, row refs |
| `cmp_` | Campaign (brief + generated output + status) | CampaignCraft | `campaign_context` → insights, learnings, experiments |
| `evl_` | Concept evaluation (AI, demo or human) | CampaignCraft | campaign |
| `exp_` | Experiment (origin: `campaign` or `growth_pilot`) | CampaignCraft / GrowthPilot | campaign, source analysis |
| `pfd_` | Performance dataset (raw CSV + validation report) | GrowthPilot | brand, optional campaign + experiment |
| `ana_` | Analysis (fact table + analysis JSON + grounding report) | GrowthPilot | dataset, campaign, experiment |
| `lrn_` | Human-reviewed learning | GrowthPilot | analysis, experiment, campaign |

### How data moves between modules

```
ConsumerMind                CampaignCraft                      GrowthPilot
 insights ──approve──►  campaign_context(insight)  ──┐
                         campaign ─► experiment ─────┼─► perf dataset ─► analysis ─► next_actions
                              ▲                      │                      │
                              │                      │                      ▼
   campaign_context(learning, experiment) ◄──── learning (human) ◄── growth experiment (origin=growth_pilot)
```

1. Only `approved` insights are offered to a campaign brief. Cross-brand links are rejected by the repository.
2. A campaign stores which insights, learnings and growth experiments it was built from (`campaign_context`).
3. A performance dataset can be linked to the campaign and experiment it measures; analyses inherit those links.
4. An analyst recommendation becomes an experiment (`origin=growth_pilot`, `source_analysis_id` set). A saved learning
   links to analysis/experiment/campaign. Both appear as selectable context in the next campaign brief.
5. `Repository.trace_campaign(id)` returns the whole lineage; reports are built from it.

## Trust boundaries (AI reliability)

1. **Instructions vs data.** The system prompt holds rules and the JSON schema. All user-supplied text (rows, brand profile,
   brief, insights) goes in a delimited `<untrusted_user_data>` block; app-generated context goes in `<trusted_context>`.
2. **Sanitisation.** Control and bidi characters removed, `<`/`>` neutralised, length capped. Rows matching
   instruction-like patterns are *excluded* from AI input and listed to the user.
3. **Schema validation.** Output must be a single JSON object that validates against a Pydantic model; one automatic repair
   retry, then a typed error and nothing is saved.
4. **Ground-truth checks after the model replies:**
   - Evidence refs must exist in the dataset; "evidence" claims with no valid refs are downgraded to "inference". Segments/personas can never be "evidence".
   - Campaign `grounded_in` IDs must be real approved insights; ungrounded concepts are flagged.
   - **Numbers:** the analyst may only cite values through `{{fact_id}}` placeholders, rendered from the calculated fact
     table. Unknown IDs render as `[unverified]`; literal performance-style numbers are flagged in the UI.
5. **Human gates.** Insights need approval before reaching CampaignCraft; campaigns need approval; analyses are saved
   only on request; learnings are written by a person.
6. **Cost controls.** Output token cap, input character cap, row cap, per-row cap; usage logged in `ai_calls`.
7. **Export safety.** CSV exports neutralise spreadsheet formula injection (`=`, `+`, `-`, `@`).

## Key design decisions

- **Placeholders instead of "please be accurate".** Prompting a model not to invent numbers is not a control. Making
  numbers impossible to write (they are substituted from a verified table) is.
- **Offline demo mode is explicit and labelled**, never a silent fallback, so an absent key can't masquerade as AI output.
- **ROAS is restricted** to advertising-type channels (keyword-detected, user-overridable). Email/organic/direct get a
  descriptive revenue-to-spend ratio only, otherwise a tiny email send cost produces a meaningless 80x "ROAS".
- **Invalid rows are excluded and reported, never repaired or summed.** Duplicates are not merged.
- **SQLite + one repository class** keeps the MVP deployable with zero infrastructure.


## v0.3 additions

```
data/*.csv ──validate──▶ analytics/ (pure pandas, NumPy, scikit-learn, SciPy; no Streamlit, no AI)
   │                     ├─ scenarios.py     revenue impact simulator (funnel × customer type)
   │                     ├─ forecasting.py   naive vs ridge vs gradient boosting, time-series CV
   │                     ├─ mmm.py           adstock + Hill, non-negative ridge, bootstrap, quality gate
   │                     ├─ optimizer.py     constrained local-search budget allocation
   │                     ├─ periods.py       YoY/MoM/WoW/custom, exact LMDI drivers
   │                     └─ decision_facts.py  extra verified facts for the AI
   ▼
bundle.compute_decision_pack()  ← ONE source of truth for Executive Overview, Decision Lab, recommendations, reports
   ▼
pages/executive.py · pages/decision_lab.py   (cached with st.cache_resource, keyed on the brand's data)
   ▼
ai/services.recommend() ─▶ validate_recommendations() ─▶ recommendations table (pending / approved / rejected)
```

- **Isolated demo database:** `context.get_repo()` returns `_demo_repo_for(data/demo_travel.sqlite3)` while `st.session_state["demo_db"]` is set. That file holds only the fictional travel brand.
- **Schema v3** (additive migration, no data rewritten):
  - experiment plan columns (baseline, MDE, alpha, power, sample size, duration, stopping rule, practical threshold)
  - `experiment_decision_log` (audit trail)
  - `recommendations` (approval status, reviewer note)
- `travel_mmm.py` generates the separate 156-week synthetic MMM series and its ground truth.
