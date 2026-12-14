"""Page-level styling. Tokens here must match web/base.css."""

import streamlit as st

# Glass needs something behind it: a still, colourless light. Colour is kept for ratings.
PAGE_CSS = """
<style>
[data-testid="stApp"] {
  background:
    linear-gradient(118deg, transparent 38%, rgba(190,208,208,.10) 47%, rgba(190,208,208,.02) 53%,
                    transparent 60%),
    radial-gradient(60% 55% at 84% 4%, rgba(117,133,135,.42), transparent 70%),
    radial-gradient(50% 60% at 8% 62%, rgba(117,133,135,.20), transparent 72%),
    radial-gradient(45% 50% at 72% 104%, rgba(117,133,135,.24), transparent 70%),
    #050606;
}
[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] {
  max-width: 1240px; padding: 20px clamp(16px, 3vw, 40px) 72px;
}
[data-testid="stVerticalBlock"] { gap: 0; }
.st-key-topbar button, .st-key-topbar button p { font-size: 15px; color: #F4F5F2; }
.st-key-home button p { font-weight: 600; letter-spacing: .01em; }
.st-key-topbar button:hover p { text-decoration: underline; text-underline-offset: 5px; }
[data-testid="stElementContainer"][data-stale="true"] { opacity: 1; }
</style>
"""


def apply_theme() -> None:
    st.html(PAGE_CSS)
