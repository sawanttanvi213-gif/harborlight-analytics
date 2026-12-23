"""The walkthrough: one linear story through the app, used by the sidebar, the step strip and the Back / Next links.

Each step is (page key, short label, the question the page answers, what to look at first).
Page keys are the internal page names in app.py; labels are what people see.
"""

from __future__ import annotations

BUSINESS_QUESTION = ("Which channels and offers are associated with higher cruise booking conversion among first time "
                     "and returning customers, and how can we prioritize opportunities to improve revenue?")

STEPS: list[tuple[str, str, str, str]] = [
    ("Overview", "Start here",
     "What is the business question, and how is the business doing?",
     "Read the question and the four headline numbers, then press Next."),
    ("ConsumerMind AI", "1. Customer research",
     "What do travellers say they need, and what gets in their way?",
     "Insights tab: run the engine and approve the insights you trust."),
    ("CampaignCraft AI", "2. Campaign plan",
     "Which campaign would address those needs, and how will we measure it?",
     "Name the campaign, pick the KPI and the approved insight, then generate."),
    ("GrowthPilot AI", "3. Channel performance",
     "Which channels and offers bring bookings and revenue, compared with last year?",
     "Year over year tab first, then Channels, Customers and Offers."),
    ("Customer Journeys", "4. Booking journey",
     "Where do visitors leave the booking journey, and for whom?",
     "Funnel tab first: the biggest leak and its two friction points."),
    ("Experiment Library", "5. Experiments",
     "Did the tested change work, and how sure are we?",
     "Results tab: the difference, its 95% interval, then your decision."),
    ("Decision Lab", "6. Forecast and budget",
     "What is likely to happen next, and which budget split is worth testing?",
     "Forecast tab, then Budget scenarios. Both are models, not measured impact."),
    ("Executive Overview", "7. Summary and actions",
     "What happened, why might it have happened, and what should we do?",
     "Five questions answered on one page; generate and review recommendations."),
    ("Reports", "8. Report",
     "What did we find and decide, in one traceable record?",
     "Every number shows its source dataset; reviewed recommendations are listed."),
]

PAGE_KEYS = [s[0] for s in STEPS]
LABELS = {s[0]: s[1] for s in STEPS}

# Workspace mode (the default): the same pages grouped by the analyst's task, without step numbers.
# The guided tour keeps the numbered story order above.
GROUPS: list[tuple[str, list[str]]] = [
    ("Home", ["Overview"]),
    ("Analyze", ["GrowthPilot AI", "Customer Journeys", "ConsumerMind AI"]),
    ("Test", ["Experiment Library"]),
    ("Plan", ["CampaignCraft AI", "Decision Lab"]),
    ("Report", ["Executive Overview", "Reports"]),
]
WORKSPACE_LABELS = {key: ("Overview" if key == "Overview" else label.split(". ", 1)[-1]) for key, label in LABELS.items()}
assert sorted(k for _, keys in GROUPS for k in keys) == sorted(PAGE_KEYS), "every page sits in exactly one group"


def position(page: str) -> int | None:
    return PAGE_KEYS.index(page) if page in PAGE_KEYS else None


def neighbours(page: str) -> tuple[str | None, str | None]:
    i = position(page)
    if i is None:
        return None, None
    return (PAGE_KEYS[i - 1] if i > 0 else None, PAGE_KEYS[i + 1] if i + 1 < len(PAGE_KEYS) else None)
