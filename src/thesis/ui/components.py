"""The two custom screens. Report text is only ever inserted as text, never as HTML."""

from pathlib import Path
from typing import Any

import streamlit as st

WEB = Path(__file__).parent / "web"


def _component(name: str):
    """Registered once per server start; restart the app after editing web/."""
    read = lambda *files: "\n".join((WEB / f).read_text() for f in files)  # noqa: E731
    return st.components.v2.component(
        f"thesis_{name}", html='<div class="thesis"></div>',
        css=read("base.css", f"{name}.css"), js=read("common.js", f"{name}.js"))


_debate = _component("debate")
_start = _component("start")


def debate_screen(view: dict[str, Any], key: str) -> str | None:
    """Show a report or a live run. Returns "stop" or "resume" when pressed."""
    return _debate(data=view, key=key, on_act_change=lambda: None).act


def start_screen(view: dict[str, Any]) -> tuple[str | None, str | None]:
    """Returns (ticker to research, saved run to open)."""
    result = _start(data=view, key="start", on_start_change=lambda: None,
                    on_open_change=lambda: None)
    return result.start, result.open
