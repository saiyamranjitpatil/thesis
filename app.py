"""THESIS interface. Start with: uv run streamlit run app.py"""

import httpx
import streamlit as st

from thesis.agents.llm import LLMError
from thesis.config import load_settings
from thesis.data.metrics import UnsupportedCompany
from thesis.data.sec import SecClient, SecError
from thesis.pipeline import Report
from thesis.runner import Busy, Runner
from thesis.store import Store
from thesis.ui.components import debate_screen, start_screen
from thesis.ui.present import debate_view, judged_by_older_referee, live_view, recent_runs
from thesis.ui.theme import apply_theme

EXPECTED = (LLMError, SecError, UnsupportedCompany, Busy, ValueError, httpx.HTTPError)

st.set_page_config(page_title="THESIS", layout="wide")
apply_theme()


@st.cache_resource
def get_runner() -> Runner:
    settings = load_settings()
    return Runner(settings, Store(settings.data_dir / "thesis.sqlite3"))


@st.cache_data(ttl=86_400, show_spinner=False)
def company_list() -> list[tuple[str, str]]:
    return SecClient(load_settings()).companies()


runner = get_runner()
store = runner.store


def go(run_id: str | None = None) -> None:
    st.query_params.clear()
    if run_id:
        st.query_params["run"] = run_id
    st.rerun()


def topbar(run_id: str | None) -> None:
    active = runner.current
    with st.container(key="topbar", horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        if st.button("THESIS", key="home", type="tertiary"):
            go()
        if active and active.run_id != run_id:
            if st.button(f"{active.ticker} is running", key="running", type="tertiary"):
                go(active.run_id)
        elif run_id and not active:
            if st.button("New research", key="new", type="tertiary"):
                go()


def start_page() -> None:
    error = st.session_state.pop("error", "")
    try:
        companies = company_list()
    except SecError as exc:
        companies, error = [], f"The SEC company list is unavailable. {exc}"
    active = runner.current
    attempt = st.session_state.get("attempt", 0)
    ticker, opened = start_screen({
        "companies": companies, "error": error, "busy": active.ticker if active else "",
        "runs": recent_runs(store.runs(), store.load), "attempt": attempt})
    if opened:
        go(opened)
    if ticker:
        st.session_state["attempt"] = attempt + 1  # the form resets even if the error repeats
        try:
            run_id = runner.start(ticker)
        except EXPECTED as exc:
            st.session_state["error"] = str(exc)
            st.rerun()
        go(run_id)


@st.fragment(run_every=1.5)
def live_page(run_id: str) -> None:
    active = runner.current
    if active is None or active.run_id != run_id:
        st.rerun()  # finished or stopped: draw the page for its new state
    if debate_screen(live_view(store.run(run_id), store.stages(run_id), active),
                     key=f"run-{run_id}") == "stop":
        runner.stop()


def stopped_page(run: dict) -> None:
    if error := st.session_state.pop("error", ""):
        run = {**run, "error": error}
    if debate_screen(live_view(run, store.stages(run["id"]), None),
                     key=f"run-{run['id']}") == "resume":
        try:
            runner.resume(run["id"])
        except EXPECTED as exc:
            st.session_state["error"] = str(exc)
        st.rerun()


chosen = st.query_params.get("run")
run = store.run(chosen) if chosen else None
topbar(run["id"] if run else None)
if run is None:
    start_page()
elif runner.current and runner.current.run_id == run["id"]:
    live_page(run["id"])
elif run["status"] == "complete" and (raw := store.load(run["id"], "report")):
    debate_screen(debate_view(Report.model_validate(raw), run["created"],
                              judged_by_older_referee(raw)), key=f"run-{run['id']}")
else:
    stopped_page(run)
