"""THESIS interface. Start with: uv run streamlit run app.py"""

from datetime import datetime

import streamlit as st

from thesis.config import load_settings
from thesis.pipeline import Report
from thesis.store import Store
from thesis.ui.debate import debate
from thesis.ui.present import debate_view, judged_by_older_referee
from thesis.ui.theme import apply_theme

st.set_page_config(page_title="THESIS", layout="wide")
apply_theme()

store = Store(load_settings().data_dir / "thesis.sqlite3")
runs = {r["id"]: r for r in store.runs() if r["status"] == "complete"}


def run_label(run_id: str) -> str:
    created = datetime.fromisoformat(runs[run_id]["created"])
    return f"{runs[run_id]['ticker']}  {created:%d %b %Y, %H:%M}"


with st.container(key="topbar"):
    left, right = st.columns([3, 1], vertical_alignment="center")
    left.html('<div class="wordmark">THESIS</div>')
    chosen = right.selectbox("Saved run", list(runs), format_func=run_label,
                             label_visibility="collapsed", disabled=not runs)

if not runs:
    st.html("<h2>No finished reports yet</h2>")
    st.write("Create one from the terminal:")
    st.code("uv run python -m thesis NVDA", language="bash")
    st.stop()

raw = store.load(chosen, "report")
if raw is None:
    st.error("This run has no saved report. Choose another one.")
    st.stop()
debate(debate_view(Report.model_validate(raw), runs[chosen]["created"],
                   judged_by_older_referee(raw)), key=f"debate-{chosen}")
