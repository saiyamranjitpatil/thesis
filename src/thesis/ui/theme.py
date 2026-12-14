"""Page-level styling. Tokens here must match debate.css."""

import streamlit as st

PAGE_CSS = """
<style>
[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] {
  max-width: 1320px; padding: 20px clamp(16px, 3vw, 40px) 72px;
}
[data-testid="stVerticalBlock"] { gap: 0; }
.wordmark { font: 600 15px/40px Geist, system-ui, sans-serif; letter-spacing: .01em; }
.st-key-topbar { border-bottom: 1px solid #2B2B30; padding-bottom: 12px; }
.st-key-topbar [data-baseweb="select"] > div {
  background: transparent; border-color: #2B2B30; font: 400 13px "Geist Mono", monospace;
}
</style>
"""


def apply_theme() -> None:
    st.html(PAGE_CSS)
