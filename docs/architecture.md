# Architecture

THESIS gives language models the work they are suited to, which is building and judging arguments. Code does everything that can be calculated or looked up.

## Evidence

`data/sec.py` reads company facts and filings from SEC EDGAR. Requests are identified, limited to four per second and cached on disk.

`data/metrics.py` turns the raw data into dated, sourced facts:

- Periods are chosen by their actual start and end dates.
- Companies change reporting tags, so alternatives are tried for each period.
- The most recently filed value is used, and restatements are noted.
- Per-share values from before a stock split are dropped rather than mixed with later ones.
- A missing value stays missing. It is never treated as zero.

`data/filings.py` extracts readable sections from the 10-K, 10-Q and earnings release. `evidence/search.py` finds relevant passages with SQLite full-text search.

`evidence/pack.py` combines both into an evidence pack small enough for a local model. Each figure has an `F` ID and each passage a `P` ID. Both analysts receive the same pack, and it is the only material they may use.

## Bull and Bear

Both agents receive the same evidence with opposite instructions, and neither sees the other's work. The reply format only accepts citation IDs that exist in the pack. Agents refer to figures by ID, such as `{F143}`, and code inserts the value.

## Code checks

`evidence/verify.py` checks each claim before the Referee sees it:

1. Every cited ID exists.
2. Every figure matches a cited fact in value, measure and period, or appears in a cited passage.
3. A quotation appears word for word in a cited passage.
4. Words such as "rose" and "fell" agree with the figures, and reported results are not described as forecasts.
5. An explanation comes from a passage about the same period as the figures.

A claim that fails goes back to its author once. If it still fails checks 1 to 4, it is rejected and shown as failed. Check 5 limits the rating instead of rejecting the claim.

## Referee

Claims are shuffled and judged one at a time, with no author attached. The Referee judges two things separately and explains each in a sentence:

1. **The statement:** does the evidence show what the claim says, including its descriptive words?
2. **The conclusion:** does it follow from the evidence, overstate it, or not follow?

Code combines the two, and the weaker part decides the rating: supported, partly supported, not supported or contradicted.

Code gives the Referee facts it would otherwise have to work out: newer figures the claim left out, whether a trend has reversed, and how big a change is relative to the company. Code can also lower a rating, for example when a claim presents a reversed trend as current. It removes any sentence of the Referee's explanation that quotes a figure missing from the evidence.

## Score

`evidence/score.py` calculates the result:

- **Rating:** supported counts 1, partly supported 0.5, anything else 0.
- **Importance:** calculated from the figures. At least 5% of revenue, assets or operating income is high, 1% to 5% is medium, and less is low. These follow common audit rules of thumb for materiality.
- **Evidence type:** a claim without any reported figure counts for 75%.

A difference under 0.15 between the two sides is reported as mixed. If fewer than three claims survive, THESIS reports that there is not enough evidence to compare them. If reversing a single ruling would change the result, confidence is set to low and the report says so.

## Runs and storage

`pipeline.py` runs the stages in order and `store.py` saves each one to SQLite as it finishes, so an interrupted run continues from its last completed stage. `runner.py` runs the work in the background, one report at a time, because the models share the computer's memory.

## Interface

The interface is Streamlit with custom components in `ui/web/`. `ui/present.py` prepares the data they display. Text from filings and models is inserted as plain text, never as HTML.
