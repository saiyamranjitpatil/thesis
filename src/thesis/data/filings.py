"""Extract readable sections from 10-K, 10-Q and earnings release documents."""

from __future__ import annotations

import re
import warnings
from datetime import date

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from thesis.data.sec import SecClient, SecError
from thesis.models import FilingText, Passage, Source

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

BLOCKS = ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br", "table")
TARGET_CHARS = 1100
MIN_PASSAGE_CHARS = 200

# (section title, heading that starts it, heading that ends it)
ANNUAL_SECTIONS = (
    ("Business", r"item\s*1\s*[.:\-—]?\s*business", r"item\s*1a\b"),
    ("Risk factors", r"item\s*1a\s*[.:\-—]?\s*risk\s+factors", r"item\s*(1b|1c|2)\b"),
    ("Management discussion", r"item\s*7\s*[.:\-—]?\s*management.{0,3}s\s+discussion",
     r"item\s*(7a|8)\b"),
    ("Market risk", r"item\s*7a\s*[.:\-—]?\s*quantitative", r"item\s*8\b"),
)
QUARTERLY_SECTIONS = (
    ("Management discussion", r"item\s*2\s*[.:\-—]?\s*management.{0,3}s\s+discussion",
     r"item\s*(3|4)\b"),
    ("Risk factors", r"item\s*1a\s*[.:\-—]?\s*risk\s+factors", r"item\s*(2|5|6)\b"),
)


def normalise(text: str) -> str:
    text = text.replace("\xa0", " ").replace("​", "")
    return re.sub(r"\s+", " ", text).strip()


def _is_numeric_table(table) -> bool:
    text = table.get_text(" ", strip=True)
    if len(text) < 40:
        return False
    digits = sum(c.isdigit() for c in text)
    return digits / len(text) > 0.12


def to_lines(html: str) -> list[str]:
    """Visible paragraphs in reading order. Numeric tables are left to the XBRL facts."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["script", "style", "ix:header"]):
        tag.decompose()
    for tag in soup.find_all(style=re.compile(r"display\s*:\s*none", re.I)):
        tag.decompose()
    for table in soup.find_all("table"):
        if not table.decomposed and _is_numeric_table(table):
            table.decompose()
    for tag in soup.find_all(BLOCKS):
        tag.insert_before("\n")
        tag.append("\n")
    for cell in soup.find_all("td"):
        cell.append(" ")
    lines = (normalise(line) for line in soup.get_text("").split("\n"))
    return [ln for ln in lines
            if ln and not re.fullmatch(r"\d{1,3}|table of contents", ln, re.I)]


def find_section(lines: list[str], start: str, end: str) -> list[str]:
    """The longest run between a start heading and the next end heading.

    Taking the longest skips the table of contents and cross references.
    """
    opening, closing = re.compile(start, re.I), re.compile(end, re.I)
    best: list[str] = []
    for i, line in enumerate(lines):
        if len(line) > 240 or not opening.match(line):
            continue
        body = []
        for following in lines[i + 1:]:
            if len(following) <= 160 and closing.match(following):
                break
            body.append(following)
        if sum(map(len, body)) > sum(map(len, best)):
            best = body
    return best if sum(map(len, best)) > 800 else []


def _split_long(line: str) -> list[str]:
    if len(line) <= TARGET_CHARS * 1.4:
        return [line]
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", line):
        if current and len(current) + len(sentence) > TARGET_CHARS:
            parts.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    return [*parts, current]


def chunk(lines: list[str]) -> list[str]:
    """Join paragraphs into passages without rewriting any of their text."""
    chunks, current = [], ""
    for piece in (p for line in lines for p in _split_long(line)):
        if current and len(current) + len(piece) > TARGET_CHARS:
            chunks.append(current)
            current = ""
        current = f"{current} {piece}".strip()
    chunks.append(current)
    return [c for c in chunks if len(c) >= MIN_PASSAGE_CHARS]


GUIDANCE = re.compile(r"\boutlook\b|\bguidance\b|\bexpect(s|ed)? to\b|\bis expected\b|"
                      r"\bare expected\b|\bwe expect\b", re.I)


def extract_passages(html: str, source: Source, form: str) -> tuple[list[Passage], list[str]]:
    lines = to_lines(html)
    problems: list[str] = []
    passages: list[Passage] = []
    if form == "8-K":
        for text in chunk(lines):
            kind = "guidance" if GUIDANCE.search(text) else "filing"
            passages.append(Passage(text=text, section="Earnings release", kind=kind,
                                    source=source))
        return passages, problems

    sections = ANNUAL_SECTIONS if form == "10-K" else QUARTERLY_SECTIONS
    for title, start, end in sections:
        body = find_section(lines, start, end)
        if not body:
            # Market risk is short or incorporated by reference in many filings.
            if title != "Market risk" and not (form == "10-Q" and title == "Risk factors"):
                problems.append(f"Could not isolate '{title}' in the {form}.")
            continue
        passages += [Passage(text=t, section=f"{form} · {title}", source=source)
                     for t in chunk(body)]
    if not passages:
        problems.append(f"No sections found in the {form}; searching the whole document.")
        passages = [Passage(text=t, section=f"{form} · Full document", source=source)
                    for t in chunk(lines)]
    return passages, problems


def _recent(submissions: dict) -> list[dict]:
    recent = submissions["filings"]["recent"]
    keys = ("form", "filingDate", "accessionNumber", "primaryDocument", "items")
    return [dict(zip(keys, values, strict=True))
            for values in zip(*(recent[k] for k in keys), strict=True)]


def _exhibits(client: SecClient, cik: int, accession: str) -> list[str]:
    """File names of the EX-99 exhibits listed on a filing's index page."""
    url = (f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/"
           f"{accession}-index.html")
    soup = BeautifulSoup(client.get_text(url), "lxml")
    names = []
    for tr in soup.find_all("tr"):
        cells = [normalise(td.get_text()) for td in tr.find_all("td")]
        link = tr.find("a", href=True)
        if link and len(cells) >= 4 and cells[3].upper().startswith("EX-99"):
            name = link["href"].rsplit("/", 1)[-1]
            if name.lower().endswith((".htm", ".html")):
                names.append(name)
    return names[:2]


def load_filing_text(client: SecClient, cik: int) -> FilingText:
    filings = _recent(client.submissions(cik))
    annual = next((f for f in filings if f["form"] == "10-K"), None)
    quarterly = next((f for f in filings if f["form"] == "10-Q"), None)
    release = next((f for f in filings if f["form"] == "8-K" and "2.02" in f["items"]), None)

    wanted: list[tuple[str, dict, str]] = []
    if annual:
        wanted.append(("10-K", annual, annual["primaryDocument"]))
    if quarterly and annual and quarterly["filingDate"] > annual["filingDate"]:
        wanted.append(("10-Q", quarterly, quarterly["primaryDocument"]))

    passages: list[Passage] = []
    documents: list[Source] = []
    problems: list[str] = []
    if release:
        try:
            names = _exhibits(client, cik, release["accessionNumber"])
            if not names:
                problems.append("The latest earnings 8-K has no readable exhibit.")
            wanted += [("8-K", release, name) for name in names]
        except SecError as exc:
            problems.append(f"Earnings release unavailable: {exc}")
    else:
        problems.append("No recent earnings release found, so guidance may be missing.")

    for form, filing, name in wanted:
        source = Source(
            accession=filing["accessionNumber"], form=form,
            filed=date.fromisoformat(filing["filingDate"]),
            url=client.document_url(cik, filing["accessionNumber"], name), concept=name)
        try:
            html = client.document(cik, filing["accessionNumber"], name)
        except SecError as exc:
            problems.append(f"{form} unavailable: {exc}")
            continue
        found, more = extract_passages(html, source, form)
        passages += found
        problems += more
        documents.append(source)
    return FilingText(passages=passages, documents=documents, warnings=problems)
