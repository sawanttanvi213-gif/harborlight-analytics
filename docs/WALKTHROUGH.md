# Harborlight Analytics: full walkthrough

This guide goes through the app from a fresh terminal to the final report, one page at a time. Each page covers:
- what to click
- what to type
- what appears
- what it means
- what to say in an interview

Every number below came from the app itself (v0.4.2), run on a fresh database with offline mode on, on 21 December
2026. All data is synthetic. Harborlight Voyages is a fictional cruise line.

---

## Part 0. Start the app (about 3 minutes)

Open PowerShell and paste these lines one at a time.

**1. Go to the project folder**

```powershell
cd "C:\Users\sawan\OneDrive\Desktop\umd resume\Projects\harborlight_analytics"
```

**2. Turn on the project's Python environment**

```powershell
.\.venv\Scripts\Activate.ps1
```

Result: your prompt now starts with `(.venv)`.
If PowerShell says scripts are blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

On a new computer, create the environment first:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**3. Check the build is healthy (optional, about 6 minutes)**

```powershell
python -m pytest -q
```

Result: `213 passed, 1 skipped`. The skipped test is the optional live OpenAI test.

**4. Check the numbers against the raw files (about 20 seconds)**

```powershell
python scripts\verify_numbers.py
```

Result: a table of 11 numbers recomputed from the CSV files, ending with `11 of 11 match.`

**5. Start the app in offline mode (no API key, no cost)**

```powershell
$env:MI_DEMO_AI = "1"
python -m streamlit run app.py --server.port 8502
```

Result: the terminal prints `Local URL: http://localhost:8502`. Open that address in your browser.
To stop the app, press Ctrl+C in this terminal.

**Optional: start on a clean database** (useful before an interview, so earlier clicks don't show)

```powershell
$env:MI_DB_PATH = "data/interview.sqlite3"
$env:MI_DEMO_AI = "1"
python -m streamlit run app.py --server.port 8502
```

A new database file is created with the synthetic Harborlight data already loaded.

**How the app is laid out**

- **Sidebar:** the eight steps in order. It also shows "AI status: Offline demo mode (no AI)".
- **Yellow banner at the top:** says the data is synthetic. It is on every page.
- **Strip under the banner:** says which step you are on and what to look at.
- **Bottom of every page:** Back and Next buttons.

---

## Start here: Overview

**What you see**

- **Heading:** "Harborlight Voyages booking analytics" and a "Start the walkthrough" button.
- **The business question:** *Which channels and offers are associated with higher cruise booking conversion
  among first time and returning customers, and how can we prioritize opportunities to improve revenue?*
- **Four numbers** for Jan 2025 to Dec 2025, compared with the year before:

| Number | Value | Change |
|---|---|---|
| Revenue | $18.24M | +4.7% YoY |
| Bookings | 6,891 | +4.5% YoY |
| Booking conversion | 2.49% | −0.06 pp YoY |
| Average booking value | $2,646 | +0.1% YoY |

- **The eight steps** and **About this project** are folded away; click either to open it.

**What it means.** Revenue grew, but the share of visitors who book fell slightly. So the growth came from more
visitors, not better conversion. The rest of the walkthrough finds where and for whom.

**Say:** "Revenue is up 4.7%, but conversion slipped 0.06 percentage points. Before I recommend anything, I want to
know where that change came from. Everything here is synthetic, and the company is fictional."

**Click:** "Start the walkthrough".

---

## How every page is laid out (v0.4.2)

Each step page follows the same order, so there is less to read at once:

1. **Step N of 8**, the title and the question the page answers.
2. **One highlighted sentence**: the key message, worked out from the data.
3. **At most four numbers** and **one chart**.
4. **Folded sections** (click to open): *Filters*, *Details* (tables, extra charts, downloads, method notes) and
   any warnings. Nothing was removed; it is one click away.
5. The **Back / Next** buttons at the bottom.

---

## Step 1. Customer research (ConsumerMind AI)

There are three tabs: Insights (opens first), Research data, Report.

**Tab: Research data**

The fictional traveller feedback (22 comments) is already loaded. It is listed under "Saved research"; open
"Fictional traveller feedback…, 22 comments" to read them. If you press the load button, the app says "Already
loaded. No duplicate was created."

To try your own file instead, open **Upload your own research**:
1. Click "Download CSV template".
2. Fill one comment per row in the `text` column.
3. Upload it, give it a name, and click "Save uploaded research".

**Tab: Insights**

1. The fictional feedback is the only dataset, so there is nothing to choose.
2. Click **Run insight engine**.

Result:
- A green message: "10 new insights are waiting for your review below."
- Three counters: Awaiting review 10, Approved 0, Rejected 0.

Each insight card shows a label, the statement and the comments behind it:

| Label | Example from this run | Evidence |
|---|---|---|
| From your data (need) | "The word 'booking' appears in 5 of 22 responses…" | R002, R007, R008, R013, R020 |
| From your data (pain point) | "4 of 22 responses mention 'price', which may point to a friction point." | R002, R011, R014, R020 |
| AI inference (positioning) | "Messaging that connects 'booking' and 'before'… is worth testing." | R002, R007, R008 |
| Unverified hypothesis | provisional persona, research gap, question to validate | none ("Test it before relying on it.") |

Under each card you can read the quoted comments. For example, R002 says: "With two kids I need the total price
including taxes and fees before I even start a booking."

3. Approve the "price" insight: click **Approve** on that card.
   Result: Awaiting review 9, Approved 1.

**Tab: Report.** A Markdown report of the analysis. Click "Download report (Markdown)" to save it.

**What it means.** In offline mode the engine is simple keyword counting. It says so: "OFFLINE DEMO (keyword
counting, not AI)". With an OpenAI key it writes real themes. Either way:
- every insight is labelled by how much evidence it has;
- nothing moves to the next step until a person approves it.

**Say:** "Every insight cites the comments behind it, and the app separates evidence from inference and from
hypothesis. Nothing flows downstream until I approve it."

**Click:** "Next: 2. Campaign plan".

---

## Step 2. Campaign plan (CampaignCraft AI)

There are four tabs: Brief and plan, Evaluate and approve, Experiments, Campaign memory.

**Tab: Brief and plan.** Only three fields are open; the brand settings are already filled and folded under
"Brand settings and options (already filled in)". Type these:

| Field | What to type |
|---|---|
| Campaign name | `Know the full price first` |
| Primary KPI | `Completed bookings` |
| Approved customer insights to build on | pick the "price" insight you approved |

Click **Save and generate campaign**.

Result:
- A message: "Campaign generated. Review and edit it below."
- A plan labelled "Offline demo output (not AI)" showing the **core message** and **two concept cards**
  side by side. Everything else is folded under "Concept details, storyboard, channels and publishing plan", and
  you can edit the text under "Edit the plan text". Inside you'll find:
  - **Strategy** built around the concept "Compare cabins with confidence." and anchored in the approved price
    insight, measured by Completed bookings.
  - **Two concepts:** "Compare cabins with confidence." and "Answer the question first". Each says which insight
    it is grounded in.
  - **Hooks**, for example "Compare cabins with confidence: the one thing to know before you book."
  - Channel suggestions, a week-by-week publishing plan, and measurement ("Primary KPI: Completed bookings").

**Tab: Evaluate and approve**

1. Click **Score concepts with AI**.
   Result: a score chart, then "Score table and reasons" folded below it. Each concept gets six 1 to 5 scores
   with a reason. Concept 1 scored Brand alignment 3, Audience
   relevance 4, Originality 3, Message clarity 4, Feasibility 3, KPI alignment 3. In offline mode these are labelled
   "Demo heuristic" placeholders.
2. You can enter your own scores under "Score or revise concept N yourself".
3. Choose "Concept to run" and click **Approve campaign**. The status becomes approved.

**Tab: Experiments**

1. Choose "Randomized A/B test".
2. Type:
   - Experiment title: `Full price on the first screen`
   - Hypothesis: `If we show the total price including taxes and fees on the first booking screen, then more
     started bookings will be completed, because customers said surprise costs made them leave.`
   - Guardrail metrics: `Average booking value, cancellations`
3. Click **Save experiment**.

Result:
- "Saved experiment exp_… It is linked to this campaign."
- A yellow warning: a randomized A/B test needs a described random assignment. Add one to "Measurement method"
  (for example "visitors are randomly split 50/50 by session"), or switch to observational.

**What it means.** The plan comes from an approved insight, and the KPI is chosen before anything runs. The app
also stops you from calling a test "randomized" without saying how people are randomized.

**Say:** "The campaign traces back to customer evidence, I pick the KPI up front, and the app warns me before I
make a causal claim I can't support."

**Click:** "Next: 3. Channel performance".

---

## Step 3. Channel performance (GrowthPilot AI)

There are five tabs: Year over year (opens first), Channels, Customers, Offers, More tools. The synthetic campaign
file is already loaded, and each tab has its filters folded under "Filters".

**Tab: Channels** (the whole file, 2024 and 2025). A highlighted sentence names the channel with the most revenue
and its share. Four numbers lead:

| Revenue | Spend | Conversion rate | ROAS (ads only) |
|---|---|---|---|
| $35,655,665.97 | $2,463,370.22 | 2.52% | 8.58x |

Open **Details** for orders, average order value, cost per order, revenue / spend (14.47x), the other charts, the
KPI tables and the CSV downloads.

**Say:** "ROAS here is last touch attribution, not incremental impact. It tells me where bookings were credited,
not what the ads caused."

**Tab: Year over year** (2025 vs 2024). The highlighted sentence reads: "Revenue is up 4.7% on the same dates a
year earlier, and conversion changed -0.06 percentage points. The growth came with a lower conversion rate, so it
was not driven by better conversion."

| Revenue growth | Conversion rate change | Revenue | Bookings |
|---|---|---|---|
| +4.68% | −0.06 pp | $18.24M | 6,891 |

Open **Details** for spend ($1.25M), conversion (2.49%), average booking value ($2,646.30), the monthly table, the
by-channel table and the leap year note (2024 had 366 days, so Feb 29 maps to Feb 28).

**Say:** "I compare equivalent date windows, adjust for the leap day, and report rate changes in percentage points,
not percent."

**Tab: Customers.** Two side-by-side columns (first time, returning) with revenue contribution and conversion
rate, and the *No double counting* check. The full table is under **Details**:

| | Customers | Bookings | Revenue | Share of revenue | Average booking value | Conversion |
|---|---|---|---|---|---|---|
| First time | 3,193 | 3,777 | $9.63M | 52.79% | $2,548.55 | 1.60% |
| Returning | 2,586 | 3,114 | $8.61M | 47.21% | $2,764.86 | 4.79% |

Also under Details:
- Blended CAC (all spend ÷ new customers): $392.68.
- CAC by channel.
- A *No double counting* check.

**Say:** "Each customer is counted once. Returning customers convert three times as well, but first time customers
still bring more than half the revenue."

**Tab: Offers.** One chart of conversion by offer. The three warnings are folded under "Why these comparisons are
not fair (3 warnings)":
- "Sample sizes differ substantially: the largest offer audience is 9.3 times the smallest."
- "Loyalty Offer: returning customers are 100% of its visitors versus 28% overall."
- "Loyalty Offer is only shown to returning customers… so it cannot be compared with offers shown to first time
  visitors."

**Say:** "Loyalty looks best, but only returning customers see it, and they book more anyway. So I compare it
within returning customers only, and even then it's an association."

**Tab: More tools.** Four folded sections: Response model (exploratory), AI analyst, Opportunities and learnings,
and Data.

**Response model**

| Holdout error (MAPE) | Same week last year baseline | Holdout R² | Training weeks | Durbin-Watson | Adjusted R² (training) |
|---|---|---|---|---|---|
| 6.92% | 12.00% | 0.82 | 83 | 2.21 | 0.94 |

**Say:** "It predicts weeks it never saw better than the naive baseline. It's exploratory, and the coefficients are
associations."

**AI analyst**

1. Choose what the analyst should use.
2. Click **Generate analysis** (or **Generate briefing** for the travel summary).
3. Every sentence shows the fact IDs behind it, plus a count of rejected statements.
4. Tick what you agree with and click **Save briefing and reviewed learnings**.

**Opportunities and learnings.** Turn a recommendation into an experiment plan with "Convert to experiment
plan".

**Data: upload your own files, or see validation**
- Upload your own CSV.
- Or choose "Flawed sample (shows validation)" to see the checks catch negative spend, duplicate rows and
  inconsistent channel names.

**Click:** "Next: 4. Booking journey".

---

## Step 4. Booking journey (Customer Journeys)

There are two tabs: Funnel and Session paths. The Funnel tab opens with: "The biggest leak is between Start
booking and Complete booking: 67.63% of the 20,868 visitors who get there leave."

**Funnel numbers**

| Landing page visitors | Completed bookings | Overall booking conversion | Largest drop off |
|---|---|---|---|
| 271,749 | 6,756 | 2.49% | 67.63% |

**Potential friction points**
1. **Start booking → Complete booking:** 67.63% of 20,868 visitors leave (14,112). Labelled *Hypothesis*.
2. **Browse itineraries → Compare cabins:** 51.93% of 171,693 visitors leave (89,152). Labelled *Hypothesis*.

More friction points, the drop-off table and the segment comparison ("Compare segments: where do the paths
diverge?") are folded below.

**Tab: Session paths** (from 4,000 synthetic sessions)

| Sessions | Session completion | Sessions that went back | Median session time |
|---|---|---|---|
| 4,000 | 2.73% | 263 | 90 s |

Under **Details**: time on page, exits, the most common paths, and page to page moves.

**What it means.** Two in three people who start a booking don't finish. That matches the research comment
about the price jumping after choosing a cabin. But the funnel shows *where* people leave, not *why*.

**Say:** "The biggest leak is at the last step, where intent is highest. Each friction point is a hypothesis with
a test attached, not a conclusion."

**Click:** "Next: 5. Experiments".

---

## Step 5. Experiments (Experiment Library)

There are three tabs: Results and decision, Plans, Sample size.

**Tab: Results and decision**

1. In the plan list, choose **Cabin comparison table redesign (EXP-CABIN-COMPARE)**.
2. Results source: choose **Saved experiment dataset (this brand)**.

Result: a highlighted sentence starting "Not proven yet…" (the interval includes zero, 85% of the plan reached),
then four numbers and the interval chart:

| Absolute lift | 95% interval | Relative lift | p-value |
|---|---|---|---|
| +1.48 pp | −0.03 pp to +2.99 pp | +6.42% | 0.0548 |

The page also shows:
- Folded under "Details": both arms, power (73%) and the test used: two proportion z-test, pooled, two sided.
- A warning: "The planned sample size has not been reached. Reading results early (peeking) inflates the false
  positive rate; follow the stopping rule."
- Folded under "Against the plan": the preregistered stopping rule (run 5 full weeks or until 7,157 units per arm).
- "No winner is declared automatically."

3. Under **Your decision**, record it:
   - Decision: **Continue to the planned sample size**.
   - Why: `The interval includes zero and only 85% of the planned sample has been reached. Following the stopping
     rule, we keep running to 7,157 per arm before deciding.`
   - Tick "Also save the decision as a reviewed learning for this brand" if you want it in the campaign memory.
   - Click **Save result and decision**. It is saved with the date, which forms an audit trail.

**Tab: Plans.** All experiment plans, including the "Full price on the first screen" test you saved in step 2.

**Tab: Sample size.** To detect +2.00 pp you need 7,157 units per arm (14,314 total), about 16 days.

**Say:** "The treatment looks better, but the interval includes zero and we're short of the planned sample. So I
continue rather than stop early for significance. The app never picks a winner. A person decides and writes why."

**Click:** "Next: 6. Forecast and budget".

The first visit to this page fits the models and takes up to a minute. You'll see grey placeholder blocks while it
works.

---

## Step 6. Forecast and budget (Decision Lab)

There are four tabs: Forecast, Budget scenarios, Revenue impact, More analysis. Settings on each tab are folded;
the defaults give the numbers below.

**Tab: Forecast**

| Selected model | Test error (WAPE) | Same week last year error | 80% range coverage on test |
|---|---|---|---|
| Ridge regression | 7.7% | 14.1% | 83% |

Under "Forecast settings" you can change:
- what to forecast (bookings, revenue or conversion);
- weeks ahead (1 to 8);
- planned spend vs the recent average (−30% to +30%).

**Say:** "Three models competed on weeks they never saw. Ridge beat the simple rule, roughly halving the error, so
it was selected. The 80% range held 83% of the actual weeks."

**Tab: Budget scenarios**

| Current weekly spend | Proposed weekly spend | Modeled extra bookings / week | Modeled extra revenue / week |
|---|---|---|---|
| $23,813 | $23,800 | +1.3 | $3.6k |

Under **Details**: the channel table, a ±20% sensitivity check and a comparison of four splits (current,
optimizer, scaled, even). All are labelled exploratory.

**Say:** "These are scenarios I would test, not proven incremental impact. Moving budget around gains very little
here, which points the effort at conversion instead."

**Response curves (MMM)**, folded at the bottom of the Budget scenarios tab as "The model behind the budget":

| Holdout error (WAPE) | Same week last year error | Holdout R² | Quality gate |
|---|---|---|---|
| 3.4% | 7.8% | 0.86 | Passed |

You'll see adstock and saturation curves by channel.

**Say:** "This is an educational marketing mix model on synthetic data, with a known answer to check against. It
passed its quality gate, but it shows associations under assumptions, not proven causes."

**Tab: Revenue impact.** The default lever is +1 pp booking completion; open "Change the levers" to move them.

| Incremental bookings | Incremental net revenue | Incremental spend | Incremental contribution |
|---|---|---|---|
| +209 | $552.2k | $0 | $165.7k |

**Tab: More analysis.** Choose one of three views:

- **Funnel opportunities:** largest absolute loss 100,056 visitors; highest abandonment rate 67.6%.
- **Customers and offers:** repeat rate in window 16.9%; blended spend per new customer $393; 12 month rebooking for
  the first cohort 38.4%.
- **Periods and drivers (YoY, MoM, WoW):** splits the revenue change exactly into visitors, conversion and booking
  value.

**Click:** "Next: 7. Summary and actions".

---

## Step 7. Summary and actions (Executive Overview)

One page answers five questions, each tagged with its analytics level.

1. **What happened?** (Descriptive)
   Revenue $18.24M (+4.7%), bookings 6,891 (+4.5%), conversion 2.49% (−0.06 pp), average booking value $2,646
   (+0.1%).
2. **Which factors are associated with the change?** (Descriptive, associations)
   The revenue change split into visitors, conversion and booking value.
3. **What is likely to happen next?** (Predictive)
   The forecast.
4. **What should we do?** (Prescriptive)
   Recommendations; see below.
5. **What is the potential financial impact?** (Prescriptive, projection)
   +1 pp booking completion = +209 bookings and $552.2k net revenue. Break even lift: 0.30 pp.

**Generate recommendations**

Click **Generate recommendations**. Five appear, each labelled "Offline demo output (not AI)" and "Waiting for
review":

| # | Recommendation | Evidence level | Confidence |
|---|---|---|---|
| 1 | Test a simpler booking completion step | Projection | medium |
| 2 | Validate the Loyalty Offer with a holdout | Inference | |
| 3 | Use the weekly forecast for short term planning | Projection | |
| 4 | Treat the MMM budget shift as a test plan, not a decision | Hypothesis | low |
| 5 | Explain the revenue change by its drivers | Evidence | high |

Open "Evidence, assumptions, risks and validation" under any recommendation to see:
- its evidence;
- a hypothesis marked "interpretation, not proven";
- confidence, assumptions and risks;
- a validation experiment and success metric;
- the fact IDs it cites.

**Approve one**
1. Under recommendation 1, open "Evidence, assumptions, risks and validation".
2. Review: **Approved by a person**.
3. Note: `Approved as a test, not a rollout. Run a randomized A/B test of a shorter final booking step for 5 weeks
   and watch average booking value as a guardrail.`
4. Click **Save review**.

**Reject one**
1. Under recommendation 4, open "Evidence, assumptions, risks and validation".
2. Review: **Rejected**.
3. Note: `The MMM is educational and on synthetic data; not enough to move real budget.`
4. Click **Save review**.

**Say:** "Python calculated every number, and the text can only cite them by ID. Anything untraceable is
rejected before I see it. And nothing is acted on until a person reviews it."

**Click:** "Next: 8. Report".

---

## Step 8. Report

**What you see.** Three counts (approved insights, experiment decisions, reviewed recommendations), the
download button, and the full report folded under "Read the full report here". The report has:
- the synthetic data banner;
- research insights and their status;
- the campaign and its experiments;
- experiment decisions with your note;
- the analytics datasets used;
- recommendations with your review status and note. Each has its hypothesis marked "not proven" and the values it
  cited, saved at the moment it was generated.

**Click:** **Download brand report (Markdown)**. A `.md` file downloads, and you can open it in any text editor.

**Say:** "Every number in the report links back to a calculation, and every decision shows who reviewed it and why.
It's a record someone else can check."

**Click:** "Back to the start" to return to the Overview.

---

## The 30-second summary for an interview

"I built a guided analytics app for a fictional cruise line in Python and Streamlit. It goes from customer
research to a campaign plan, channel and funnel analysis, an A/B test decision, a forecast, budget scenarios, and
reviewed recommendations. Python calculates every number. The AI layer can only cite numbers by fact ID, and a
person approves every insight, decision and recommendation. The data is synthetic, so the results show the
method, not real business results."

## Things to know before you demo

- The first visit to Forecast and budget or to Summary and actions takes up to a minute. After that it is cached
  until the app restarts. Open both pages once before an interview.
- Offline mode is clearly labelled. The insights are keyword counts and the campaign text is a template. With an
  OpenAI key (in `.env`), the same pages produce model-written text, still checked against the fact table. A live
  OpenAI run has not been tested.
- Clicking through adds records (approved insights, campaigns, decisions). For a clean start, use a new
  `MI_DB_PATH`, as in Part 0.
