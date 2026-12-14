"""The Debate screen: one component, so opening a claim never reloads the page."""

from pathlib import Path
from typing import Any

import streamlit as st

HERE = Path(__file__).parent

# Registered once per server start; restart the app after editing the CSS or JS.
_render = st.components.v2.component(
    "thesis_debate", html='<div id="thesis-debate"></div>',
    css=(HERE / "debate.css").read_text(), js=(HERE / "debate.js").read_text())


def debate(view: dict[str, Any], key: str) -> None:
    _render(data=view, key=key)
