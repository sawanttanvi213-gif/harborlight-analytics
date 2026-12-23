"""Build the app walkthrough deck (PowerPoint) and PDF from docs/walkthrough/shots.

Run from the project root:  .venv/Scripts/python scripts/build_walkthrough.py
Outputs: docs/walkthrough/Harborlight_App_Walkthrough.pptx and .pdf
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "walkthrough" / "shots"
OUT = ROOT / "docs" / "walkthrough"

INK = (0x0D, 0x0D, 0x0D)
MUTED = (0x5C, 0x5C, 0x58)
TEAL = (0x00, 0x74, 0x6D)
PAPER = (0xFE, 0xFD, 0xFB)
RULE = (0xDD, 0xDB, 0xD5)
FONT = "Segoe UI"

SECTIONS = {
    "01": "Overview",
    "cp": "Channel performance",
    "bj": "Booking journey",
    "cr": "Customer research",
    "cg": "Campaign plan",
    "ex": "Experiments",
    "fb": "Forecast and budget",
    "sa": "Summary and actions",
    "rp": "Report",
    "tour": "Guided tour",
}

# (file stem, section key, heading, instructions). Instructions are about two lines each.
SLIDES = [
    ("01_overview", "01", "Start here",
     "The four headline KPIs compare 2025 with 2024 (revenue $18.24M, up 4.7%). "
     "Click Open channel performance to explore, or Take the guided tour for the 8-step story."),
    ("02_cp_yoy_top", "cp", "Year over year: filters and summary",
     "Set dates, channels, campaigns, customer types and offers in Filters; your picks carry over to every view. "
     "The summary box explains the change in plain words: revenue +4.68% while conversion fell 0.06 pp."),
    ("03_cp_yoy_chart", "cp", "Year over year: month by month",
     "Blue bars are the selected period, red bars the prior year, so you can see which months ran ahead. "
     "Open Details for the full comparison table; a note appears when the two windows differ in length."),
    ("04_cp_channels_top", "cp", "Channels: where revenue comes from",
     "Pick channels and the channels where ROAS applies; the headline names the top source (Paid Search, 35.87%). "
     "ROAS here is last-touch attribution, not incremental impact."),
    ("05_cp_channels_chart", "cp", "Channels: revenue against spend",
     "Compare revenue (blue) with spend (green) for each channel. "
     "Open Details for orders, cost per order and revenue per dollar spent, plus data checks and export."),
    ("06_cp_customers", "cp", "Customers: first-time vs returning",
     "Returning customers convert at 4.79% against 1.60% for first-time visitors. "
     "Each customer is counted once per window, so nothing is double counted; Details holds the cohort tables."),
    ("07_cp_offers", "cp", "Offers: conversion with intervals",
     "Each bar shows an offer's conversion rate with its 95% interval. "
     "Read the fairness warnings first: offers reached different audiences, so gaps are associations, not proof."),
    ("08_cp_tools_model", "cp", "More tools: response model",
     "Choose an outcome (weekly bookings or revenue) and inputs such as channel spend, promotions and holidays. "
     "Judge it by holdout error (MAPE 6.92%) against the same-week-last-year baseline (12.00%)."),
    ("09_cp_tools_analyst", "cp", "More tools: AI analyst",
     "Choose what the analyst may use, add context and an objective, then generate a write-up. "
     "It works only from verified KPIs and flags any number it writes itself."),
    ("10_cp_tools_opps", "cp", "More tools: opportunities and learnings",
     "Analyses you save in the AI analyst land here, ready to turn into experiment plans. "
     "The panel stays empty until you save one."),
    ("11_cp_tools_data", "cp", "More tools: your own data",
     "Upload your own campaign CSV in the same format, or load the flawed sample to watch validation catch errors. "
     "The data dictionary lists every expected column."),
    ("12_bj_funnel", "bj", "Funnel: where visitors drop out",
     "Follow 271,749 landing-page visitors through each step to 6,756 completed bookings. "
     "The biggest leak is Start booking to Complete booking, where 67.63% leave."),
    ("13_bj_friction", "bj", "Potential friction points",
     "Steps are ranked by drop-off, each with a possible explanation and a way to test it. "
     "Treat these as hypotheses: the counts show where visitors leave, not why."),
    ("14_bj_sessions", "bj", "Session paths",
     "Upload or filter clickstream sessions to see completion (2.73% of 4,000 sessions) and backtracking. "
     "The chart shows median time on page and exit rate for each step."),
    ("15_cr_insights", "cr", "Insights: run the engine",
     "Press Run insight engine to pull needs and pain points out of 22 traveller comments. "
     "The counters show how many insights await review, are approved or are rejected."),
    ("16_cr_review", "cr", "Insights: review and approve",
     "Open Evidence to see the source rows, edit the wording if needed, then Approve or Reject. "
     "Only approved insights flow into the campaign plan."),
    ("17_cr_data", "cr", "Research data",
     "The traveller feedback is loaded and listed under Saved research. "
     "Use Upload your own research to analyse a different file."),
    ("18_cr_report", "cr", "Research report",
     "A consumer research report built from approved insights, each labelled by evidence level. "
     "Click Download report (Markdown) to share it."),
    ("19_cp_brief", "cg", "Brief and plan",
     "Pick an active campaign or + New campaign, set the name and primary KPI, and choose approved insights. "
     "Then press Save brief, or Save and generate campaign."),
    ("20_cp_plan", "cg", "The generated plan",
     "You get a core message and two concepts, each tied to the insight IDs it is grounded in. "
     "Expand the sections below to edit hooks, captions, storyboard, channels and measurement."),
    ("21_cp_evaluate", "cg", "Evaluate and approve",
     "Score concepts rates each one 1 to 5 on brand fit, audience relevance, originality, clarity, feasibility and KPI fit. "
     "Adjust scores by hand if you disagree, then approve the winner."),
    ("22_cp_experiments", "cg", "Plan an experiment",
     "Choose an observational comparison or a randomized A/B test, then write the title, hypothesis and control. "
     "Observational designs are flagged because they show associations only."),
    ("23_cp_memory", "cg", "Campaign memory",
     "Past campaigns and the experiments proposed from performance analysis are kept here. "
     "Use them as context when you write a new brief."),
    ("24_ex_results", "ex", "Results",
     "Choose a plan, then enter numbers, upload a CSV or use the saved dataset. "
     "The verdict is plain: +1.48 pp for the cabin table, but the 95% interval (-0.03 to +2.99) includes zero."),
    ("25_ex_decision", "ex", "Record your decision",
     "No winner is declared automatically: pick a decision, write why, and press Save result and decision. "
     "Tick the box to save it as a learning; every change is kept in an audit trail."),
    ("26_ex_plans", "ex", "Plans",
     "Filter experiments by status, design and origin to find a plan. "
     "Open any plan to see its hypothesis, primary KPI and saved results."),
    ("27_ex_samplesize", "ex", "Sample size",
     "Enter the baseline conversion and the smallest effect worth detecting: 7,157 units per arm, about 16 days. "
     "Save the settings as a plan so the stopping rule is fixed before the test starts."),
    ("28_fb_forecast", "fb", "Forecast",
     "Models compete on 12 held-out weeks; Ridge regression wins with 7.7% error against 14.1% for last year's value. "
     "Open Forecast settings to change what is forecast, how far ahead, and planned spend."),
    ("29_fb_budget", "fb", "Budget scenarios",
     "An educational marketing-mix model suggests a new split adds about 1.3 bookings a week ($3.6k). "
     "Treat it as a test plan: validate the largest shift with a holdout before moving budget."),
    ("30_fb_revenue", "fb", "Revenue impact",
     "Set levers such as +1 pp booking completion to project bookings and net revenue (+209 bookings, $552.2k). "
     "Labels keep observed baselines, assumptions and projections apart."),
    ("31_fb_periods", "fb", "More analysis: periods and drivers",
     "The revenue change is split exactly into traffic, conversion rate and average booking value. "
     "Open Comparison settings to switch between year, month, week or custom periods."),
    ("32_fb_funnel", "fb", "More analysis: funnel opportunities",
     "Compares the step losing the most people with the step with the highest abandonment rate. "
     "The bars project net revenue from a 1-point gain at each step."),
    ("33_fb_customers", "fb", "More analysis: customers and offers",
     "Repeat rate (16.9%), blended spend per new customer ($393) and 12-month rebooking (38.4%) sit up top. "
     "Below are the customer table and cohort retention."),
    ("34_sa_what", "sa", "1. What happened?",
     "This page answers five questions in order, each labelled descriptive, predictive or prescriptive. "
     "The first shows the headline KPIs against a year earlier, with the weekly revenue chart."),
    ("35_sa_why", "sa", "2. Which factors are associated?",
     "The revenue split, the biggest funnel leak, and the customer, offer and channel findings in one place. "
     "Every line is an association, not a cause."),
    ("36_sa_do", "sa", "3 to 5. Next, actions and impact",
     "Read the 4-week forecast, then press Generate recommendations; each one cites verified facts by ID. "
     "Nothing is acted on until a person approves it; the impact section sizes the opportunity."),
    ("37_rp_report", "rp", "One traceable record",
     "Everything approved, decided and reviewed, with counts at the top. "
     "Click Download brand report (Markdown), or read the full report on the page."),
    ("38_tour", "tour", "Walk it as a story",
     "Switch on Guided tour in the sidebar to see the work as 8 numbered steps, from research to report. "
     "Back and Next buttons move between steps; switch it off to return to the workspace."),
]

# ---- geometry, in inches on a 13.333 x 7.5 slide ----
W, H = 13.333, 7.5
IMG_X, IMG_Y, IMG_W = 0.5, 1.05, 8.8
IMG_H = IMG_W / 1.6
COL_X, COL_W = 9.75, 3.1
DPI = 144  # PDF render: 1920 x 1080


def rgb(c):
    return RGBColor(*c)


def section_counts():
    order, seen = [], {}
    for _, key, _, _ in SLIDES:
        if key not in seen:
            seen[key] = len(order)
            order.append(key)
    return order


# ---------------------------------------------------------------- PowerPoint
def _text(slide, x, y, w, h, text, size, color=INK, bold=False, anchor=MSO_ANCHOR.TOP, spacing=None, align=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    paras = text if isinstance(text, list) else [text]
    for i, t in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = t
        if spacing:
            p.space_after = Pt(spacing)
        if align is not None:
            p.alignment = align
        f = p.runs[0].font
        f.name, f.size, f.bold, f.color.rgb = FONT, Pt(size), bold, rgb(color)
    return box


def _rule(slide, x, y, w, color=RULE, weight=1.0):
    ln = slide.shapes.add_connector(1, Inches(x), Inches(y), Inches(x + w), Inches(y))
    ln.line.color.rgb = rgb(color)
    ln.line.width = Pt(weight)


def _bg(slide):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(PAPER)


def build_pptx(path: Path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    total = len(SLIDES)

    # Title
    s = prs.slides.add_slide(blank)
    _bg(s)
    _text(s, 0.9, 2.2, 11, 1.2, "Harborlight Voyages booking analytics", 40, bold=True)
    _text(s, 0.9, 3.35, 11, 0.6, "App walkthrough: every page and function, with how to use it", 22, MUTED)
    _rule(s, 0.9, 4.25, 2.0, TEAL, 3)
    _text(s, 0.9, 4.55, 11, 1.2, [
        "A Streamlit workspace for a senior marketing analyst: channels, offers, the booking funnel, "
        "customer research, campaign planning, experiments, forecasts and an executive summary.",
    ], 15, MUTED)

    # Contents
    s = prs.slides.add_slide(blank)
    _bg(s)
    _text(s, 0.9, 0.7, 11, 0.8, "What is inside", 30, bold=True)
    lines, n = [], 3
    for key in section_counts():
        count = sum(1 for _, k, _, _ in SLIDES if k == key)
        lines.append(f"{SECTIONS[key]}: slide {n}")
        n += count
    half = (len(lines) + 1) // 2
    _text(s, 0.9, 1.8, 5.5, 4.5, lines[:half], 18, spacing=14)
    _text(s, 6.9, 1.8, 5.5, 4.5, lines[half:], 18, spacing=14)
    _text(s, 0.9, 6.5, 11.5, 0.5,
          "The sidebar groups pages as Home, Analyze, Test, Plan and Report. Filters you set on one view carry over to the others.",
          13, MUTED)

    for i, (stem, key, heading, body) in enumerate(SLIDES, start=3):
        s = prs.slides.add_slide(blank)
        _bg(s)
        _text(s, IMG_X, 0.42, 8, 0.4, SECTIONS[key], 14, TEAL, bold=True)
        _text(s, COL_X, 0.42, COL_W, 0.4, f"{i} / {total + 2}", 12, MUTED, align=PP_ALIGN.RIGHT)
        pic = s.shapes.add_picture(str(SHOTS / f"{stem}.jpg"), Inches(IMG_X), Inches(IMG_Y), width=Inches(IMG_W))
        pic.line.color.rgb = rgb(RULE)
        pic.line.width = Pt(0.75)
        _text(s, COL_X, IMG_Y, COL_W, 1.4, heading, 22, bold=True)
        _rule(s, COL_X, IMG_Y + 1.5, 0.9, TEAL, 2.5)
        _text(s, COL_X, IMG_Y + 1.75, COL_W, 3.8, _sentences(body), 15, INK, spacing=10)
        s.notes_slide.notes_text_frame.text = f"{heading}. {body}"

    prs.save(path)
    return len(prs.slides)


# ---------------------------------------------------------------------- PDF
def _font(bold=False, semibold=False, size=20):
    fonts = Path("C:/Windows/Fonts")
    name = "segoeuib.ttf" if bold else "seguisb.ttf" if semibold else "segoeui.ttf"
    try:
        return ImageFont.truetype(str(fonts / name), size)
    except OSError:
        return ImageFont.load_default()


def _wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _px(v):
    return int(round(v * DPI))


def _para(draw, x, y, text, font, width, fill, line_gap=1.35):
    lh = int(font.size * line_gap)
    for line in _wrap(draw, text, font, width):
        draw.text((x, y), line, font=font, fill=fill)
        y += lh
    return y


def _sentences(body):
    if ". " in body:
        a, b = body.split(". ", 1)
        return [a + ".", b]
    return [body]


def build_pdf(path: Path):
    size = (_px(W), _px(H))
    pages, total = [], len(SLIDES)
    pt = lambda p: int(round(p * DPI / 72))  # points to px

    im = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(im)
    d.text((_px(0.9), _px(2.2)), "Harborlight Voyages booking analytics", font=_font(True, size=pt(40)), fill=INK)
    d.text((_px(0.9), _px(3.35)), "App walkthrough: every page and function, with how to use it", font=_font(size=pt(22)), fill=MUTED)
    d.rectangle([_px(0.9), _px(4.25), _px(2.9), _px(4.25) + 6], fill=TEAL)
    _para(d, _px(0.9), _px(4.55), "A Streamlit workspace for a senior marketing analyst: channels, offers, the booking funnel, "
          "customer research, campaign planning, experiments, forecasts and an executive summary.",
          _font(size=pt(15)), _px(11), MUTED)
    pages.append(im)

    im = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(im)
    d.text((_px(0.9), _px(0.7)), "What is inside", font=_font(True, size=pt(30)), fill=INK)
    lines, n = [], 3
    for key in section_counts():
        lines.append(f"{SECTIONS[key]}: slide {n}")
        n += sum(1 for _, k, _, _ in SLIDES if k == key)
    half = (len(lines) + 1) // 2
    f = _font(size=pt(18))
    for col, chunk in ((0.9, lines[:half]), (6.9, lines[half:])):
        y = _px(1.8)
        for line in chunk:
            d.text((_px(col), y), line, font=f, fill=INK)
            y += int(pt(18) * 1.35) + pt(14)
    _para(d, _px(0.9), _px(6.5), "The sidebar groups pages as Home, Analyze, Test, Plan and Report. "
          "Filters you set on one view carry over to the others.", _font(size=pt(13)), _px(11.5), MUTED)
    pages.append(im)

    for i, (stem, key, heading, body) in enumerate(SLIDES, start=3):
        im = Image.new("RGB", size, PAPER)
        d = ImageDraw.Draw(im)
        d.text((_px(IMG_X), _px(0.42)), SECTIONS[key], font=_font(True, size=pt(14)), fill=TEAL)
        cf, label = _font(size=pt(12)), f"{i} / {total + 2}"
        d.text((_px(COL_X + COL_W) - d.textlength(label, font=cf), _px(0.42)), label, font=cf, fill=MUTED)
        shot = Image.open(SHOTS / f"{stem}.jpg").convert("RGB")
        shot = shot.resize((_px(IMG_W), _px(IMG_H)), Image.LANCZOS)
        x0, y0 = _px(IMG_X), _px(IMG_Y)
        im.paste(shot, (x0, y0))
        d.rectangle([x0 - 1, y0 - 1, x0 + shot.width, y0 + shot.height], outline=RULE, width=1)
        y = _para(d, _px(COL_X), _px(IMG_Y), heading, _font(True, size=pt(22)), _px(COL_W), INK, 1.2)
        y = max(y, _px(IMG_Y + 1.5))
        d.rectangle([_px(COL_X), y, _px(COL_X + 0.9), y + 5], fill=TEAL)
        y += _px(0.25)
        bf = _font(size=pt(15))
        for s in _sentences(body):
            y = _para(d, _px(COL_X), y, s, bf, _px(COL_W), INK) + pt(10)
        pages.append(im)

    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=DPI)
    return len(pages)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    missing = [s for s, *_ in SLIDES if not (SHOTS / f"{s}.jpg").exists()]
    if missing:
        raise SystemExit(f"missing screenshots: {missing}")
    n1 = build_pptx(OUT / "Harborlight_App_Walkthrough.pptx")
    n2 = build_pdf(OUT / "Harborlight_App_Walkthrough.pdf")
    print(f"pptx slides: {n1}, pdf pages: {n2}")
