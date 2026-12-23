"""Reusable presentational helpers. All user supplied text is HTML escaped before it is rendered."""

from __future__ import annotations

import html
from contextlib import contextmanager
from typing import Callable, Iterator

import streamlit as st

from ..models import CATEGORY_LABELS, EVIDENCE_LABELS

BADGES = {
    "demo": "demo", "real": "real", "ai": "ai", "approved": "approved", "warn": "warn", "muted": "muted",
}


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


def md_safe(text: object) -> str:
    """Escape dollar signs so Streamlit markdown does not read "$1 ... $2" as a LaTeX formula."""
    return ("" if text is None else str(text)).replace("$", "\\$")


def badge(kind: str, text: str) -> str:
    return f'<span class="mi-badge {BADGES.get(kind, "muted")}">{esc(text)}</span>'


def source_badge(source_label: str) -> str:
    """Badge that tells the user where a dataset came from."""
    if source_label in {"demo_fictional", "demo_synthetic"}:
        return ""   # v0.5.0: the bundled case carries no per-dataset label; the Overview's About note says what it is
    return badge("real", "Your uploaded data")


def ai_badge(ai_source: str, status: str | None = None) -> str:
    if status == "approved":
        return badge("approved", "Human approved")
    if ai_source == "demo":
        return badge("warn", "Rule-based output (not AI)")
    if ai_source == "human":
        return badge("real", "Written by you")
    return badge("ai", "AI suggestion, needs your review")


def evidence_badge(evidence_type: str) -> str:
    kind = {"evidence": "real", "inference": "ai", "hypothesis": "warn"}.get(evidence_type, "muted")
    return badge(kind, EVIDENCE_LABELS.get(evidence_type, evidence_type))


def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category.replace("_", " ").title())


def page_header(title: str, subtitle: str = "") -> None:
    """Every walkthrough page opens the same way: where you are, the page title, and the one question it answers."""
    from .. import story
    step = next((i for i, (_, label, _, _) in enumerate(story.STEPS) if i and label.split(". ", 1)[-1] == title), None)
    if step and guided():
        st.markdown(f'<p class="mi-step">Step {step} of {len(story.STEPS) - 1}</p>', unsafe_allow_html=True)
    st.markdown(f"# {title}")
    if subtitle:
        st.markdown(f'<p class="mi-sub">{esc(subtitle)}</p>', unsafe_allow_html=True)


def takeaway(text: str) -> None:
    """The one message to read first on a page or tab. Text must come from calculated values, never typed results."""
    st.markdown(f'<div class="mi-takeaway" role="note">{esc(text)}</div>', unsafe_allow_html=True)


def details(label: str = "Details", expanded: bool | None = None):
    """Secondary material (tables, method notes, extra charts) sits behind one disclosure per section."""
    return st.expander(label, expanded=expanded)


# ---------------------------------------------------------------- workspace mode (v0.5.0)
# Analysis disclosures open by default for the analyst; forms, uploads and settings stay folded.
OPEN_IN_WORKSPACE = ("Details", "Filters", "Model details", "Diagnostics", "Why these comparisons",
                     "Weekly revenue", "Customers, offers", "Projected revenue", "Verified facts", "Read the full report")


def guided() -> bool:
    """True when the guided tour is on; False is the analyst workspace (the default)."""
    return bool(st.session_state.get("guided", False))


def install_workspace_defaults() -> None:
    """Wrap st.expander once so an analysis disclosure opens in workspace mode.

    The wrapper reads this session's own state on every call, so sessions never affect each other.
    An explicit expanded= argument always wins.
    """
    if getattr(st.expander, "_mi_wrapped", False):
        return
    original = st.expander

    def expander(label: str, expanded: bool | None = None, **kwargs):
        if expanded is None:
            expanded = (not guided()) and str(label).startswith(OPEN_IN_WORKSPACE)
        return original(label, expanded=expanded, **kwargs)

    expander._mi_wrapped = True
    st.expander = expander


# ---------------------------------------------------------------- shared filters (v0.5.0)
# One selection per dimension, shared by every filter that shows that dimension (the year over year,
# customer and offer views). Each widget keeps its own key; a change copies the choice to the others.
def _shared_registry() -> dict:
    return st.session_state.setdefault("_mi_shared", {})


def _copy_to_peers(dim: str, source_key: str) -> None:
    value = st.session_state.get(source_key)
    st.session_state[f"shared_{dim}"] = value
    for key, options in _shared_registry().get(dim, {}).items():
        if key == source_key or options is None:
            continue
        if dim == "window":
            lo, hi = options
            if isinstance(value, (list, tuple)) and len(value) == 2:
                st.session_state[key] = (min(max(value[0], lo), hi), max(min(value[1], hi), lo))
        else:
            picked = [v for v in (value or []) if v in options]
            st.session_state[key] = picked or list(options)


def shared_multiselect(col, label: str, values: list[str], key: str, dim: str) -> list[str]:
    """A multiselect whose choice follows the shared filter for its dimension."""
    _shared_registry().setdefault(dim, {})[key] = list(values)
    shared = st.session_state.get(f"shared_{dim}")
    if key not in st.session_state:
        picked = [v for v in (shared or values) if v in values]
        st.session_state[key] = picked or list(values)
    return col.multiselect(label, values, key=key, on_change=_copy_to_peers, args=(dim, key))


def shared_date_range(label: str, default: tuple, lo, hi, key: str):
    """A date range input whose choice follows the shared window, clamped to this dataset's dates."""
    _shared_registry().setdefault("window", {})[key] = (lo, hi)
    shared = st.session_state.get("shared_window")
    if key not in st.session_state:
        if isinstance(shared, (list, tuple)) and len(shared) == 2:
            st.session_state[key] = (min(max(shared[0], lo), hi), max(min(shared[1], hi), lo))
        else:
            st.session_state[key] = default
    return st.date_input(label, min_value=lo, max_value=hi, key=key, on_change=_copy_to_peers, args=("window", key))


def pick_one(label: str, options: dict, key: str, index: int = 0):
    """A selector that only appears when there is a real choice. One option: use it and show nothing."""
    labels = list(options)
    if len(labels) == 1:
        return options[labels[0]]
    return options[st.selectbox(label, labels, index=index, key=key)]


def card(title: str, body_html: str, badges_html: str = "") -> None:
    """body_html must already be safe (use esc() on any user text)."""
    st.markdown(f'<div class="mi-card">{badges_html}<h4>{esc(title)}</h4>{body_html}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="mi-note">{esc(text)}</div>', unsafe_allow_html=True)


def empty_state(title: str, message: str, action_label: str | None = None, on_click: Callable | None = None,
                key: str | None = None) -> None:
    st.markdown(f'<div class="mi-empty"><h4>{esc(title)}</h4><p>{esc(message)}</p></div>', unsafe_allow_html=True)
    if action_label and on_click:
        st.button(action_label, on_click=on_click, key=key or f"empty_{title}")


def ai_unavailable(ai) -> bool:
    """Show an actionable notice and return True when AI actions must be disabled."""
    if ai.is_available:
        return False
    st.warning("AI is off: no `OPENAI_API_KEY` found. Add one and restart, or start with `MI_DEMO_AI=1` "
               "for labelled rule-based output. Everything else still works.")
    return True


def show_warnings(warnings: list[str]) -> None:
    for w in warnings:
        st.warning(w)


def mode_banner(ai) -> str:
    return {"openai": "OpenAI connected", "demo": "Rule-based mode (no AI key)", "unavailable": "AI not configured"}[ai.mode]


def kpi_row(items: list[tuple[str, str, str | None]]) -> None:
    """items: (label, value, help). Renders in rows of up to 4 so it wraps on small screens."""
    for start in range(0, len(items), 4):
        chunk = items[start:start + 4]
        cols = st.columns(len(chunk))
        for col, (label, value, help_text) in zip(cols, chunk):
            col.metric(label, value, help=help_text)


@contextmanager
def loading_skeleton(label: str, blocks: int = 3) -> Iterator[None]:
    """Placeholder shaped like the result (a title and text lines per block) while slow work runs.

    Replaces circular spinners. The label is announced to screen readers and shown as a caption.
    """
    slot = st.empty()
    block = ('<div class="mi-skel-block"><span class="mi-skel-line is-title"></span>'
             '<span class="mi-skel-line"></span><span class="mi-skel-line"></span>'
             '<span class="mi-skel-line is-short"></span></div>')
    slot.markdown(f'<div class="mi-skel" role="status" aria-live="polite">'
                  f'<p class="mi-skel-label">{esc(label)}</p>{block * blocks}</div>', unsafe_allow_html=True)
    try:
        yield
    finally:
        slot.empty()
