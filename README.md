# THESIS

**Two AI analysts argue about a company using its SEC filings. A third checks whether their claims hold up.**

THESIS is an equity research prototype that runs entirely on your own computer. You enter a US ticker. A Bull and a Bear each build a case from the same evidence, code checks every figure and quotation they use, and a Referee judges each claim without knowing who wrote it. The result says which case is better supported by the filings. It never says buy or sell.

> Research and education only. This is not financial advice, and the AI explanations can be wrong.

## Why it works this way

Language models write convincing financial arguments that contain invented numbers, misread periods and conclusions the evidence does not support. THESIS is built around that problem:

- **Numbers come from filings, not from the model.** Financial facts are extracted from SEC data by code. Agents cite facts by ID, and code fills in the values.
- **Code checks claims before any model judges them.** Every figure, period, quotation and direction word is compared with the cited source.
- **The Referee is blind.** It sees claims in shuffled order, with no author attached.
- **The verdict is arithmetic.** Code calculates it from the Referee's ratings. No model chooses the final result.
- **Everything is traceable.** Each claim links back to the filing on sec.gov.

## How it works

```mermaid
flowchart LR
    SEC[SEC EDGAR] --> E[Evidence pack<br/>figures and passages]
    E --> Bull
    E --> Bear
    Bull --> C[Code checks]
    Bear --> C
    C --> R[Referee<br/>one claim at a time]
    R --> S[Score<br/>calculated by code]
    S --> Report
```

| Stage | What happens | Done by |
|---|---|---|
| Evidence | Reads the latest 10-K, 10-Q and earnings release, calculates ratios and trends, selects relevant passages | Code |
| Bull and Bear | Write about four claims each from identical evidence, without seeing each other | Qwen3 8B |
| Checks | Reject invented figures, wrong periods, altered quotations and wrong directions; the agent gets one attempt to fix a claim | Code |
| Referee | Judges whether the evidence shows the statement and whether the conclusion follows | Qwen3 8B |
| Score | Weighs the ratings by importance to the company | Code |

More detail: [Architecture](docs/architecture.md) and [Evaluation](docs/evaluation.md).

## Getting started

You need:

- Python 3.11 and [uv](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com)
- About 16 GB of memory. THESIS was developed on an Apple M3 with 16 GB and has not been tested on other hardware.

```bash
# 1. Install the dependencies
uv sync

# 2. Download the model (about 5 GB)
ollama pull qwen3:8b

# 3. Create your local settings, then add a contact email to the new file
cp .env.example .env
```

The SEC asks automated clients to identify themselves, so `SEC_CONTACT_EMAIL` is required. It is sent only to the SEC, and `.env` is ignored by Git.

```bash
# 4. Start the app
uv run streamlit run app.py
```

Open http://localhost:8501, search for a company and start a run. A report usually takes 10 to 20 minutes. You can leave the page while it runs, or stop it and continue later.

To use the command line instead:

```bash
uv run python -m thesis MSFT
uv run python -m thesis MSFT --resume RUN_ID   # continue an interrupted run
```

### Settings

| Variable | Default | Purpose |
|---|---|---|
| `SEC_CONTACT_EMAIL` | none, required | Identifies you to the SEC |
| `THESIS_MODEL` | `qwen3:8b` | Model for all three agents |
| `THESIS_DRAFT_MODEL` | `qwen2.5:3b` | Smaller model used with `--draft`; install it separately |
| `THESIS_NUM_CTX` | `8192` | Model context size |
| `THESIS_DATA_DIR` | `data/` | Saved runs and cached filings |
| `OLLAMA_URL` | `http://localhost:11434` | Address of Ollama |

## Scope and limits

- **Companies:** US-listed, non-financial companies that file a 10-K. Banks, insurers, real estate companies and foreign filers are refused with an explanation.
- **Evidence:** company filings and earnings releases only. There is no news, competitor data, share price or valuation in the analysis.
- **Reliability:** the Referee is a small local model and its ratings can change between runs. Read the claims and their sources, not only the headline. See [Evaluation](docs/evaluation.md) for what has been measured.

## Development

```bash
uv run pytest                                          # unit and integration tests, no model needed
uv run ruff check .                                    # lint
uv run python evals/validate_financials.py NVDA MSFT   # compare figures with the filings
uv run python evals/referee_eval.py                    # test the Referee on labelled claims
uv run python evals/consistency.py RUN_ID              # measure how stable its ratings are
```

```
app.py               Streamlit entry point
src/thesis/data/     SEC client, financial metrics, filing text
src/thesis/evidence/ Evidence selection, claim checks, trends, scoring
src/thesis/agents/   Bull, Bear and Referee, with their prompts
src/thesis/ui/       Interface
evals/               Labelled claims, evaluation scripts and results
tests/               Automated tests
```

## Credits

Financial data comes from [SEC EDGAR](https://www.sec.gov/edgar). The interface uses the Geist typefaces under the [SIL Open Font License](static/fonts/OFL.txt). THESIS is not affiliated with or endorsed by the SEC.

## Licence

Released under the [MIT License](LICENSE). The Geist typefaces keep their own licence.
