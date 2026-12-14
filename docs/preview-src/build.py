"""Build docs/preview.html. Run: uv run python docs/preview-src/build.py"""

import json
from pathlib import Path
from urllib.parse import quote

from thesis.config import load_settings
from thesis.data.market import load_market
from thesis.data.metrics import load_financials
from thesis.data.sec import SecClient
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import check_claim
from thesis.models import Claim

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
pack = EvidencePack.model_validate_json((ROOT / "evals/golden/nvda_pack.json").read_text())
fin = load_financials(SecClient(load_settings()), "NVDA")
market = load_market("NVDA")
facts = {f.id: f for f in pack.facts}

# side, title, statement, why it matters, cited ids, sample ruling, sample referee note
SAMPLES = [
    ("bull", "Growth at very large scale", "Revenue reached {F143} in FY2026, up {F216}.",
     "Demand expanded strongly even from a large base.", ["F143", "F216"], "supported",
     "The reported figures show it."),
    ("bull", "Cash generation is strong", "Free cash flow was {F171} in FY2026.",
     "The business can fund investment and shareholder returns.", ["F171", "F155"], "supported",
     "The figure is reported and the conclusion follows."),
    ("bull", "A full-stack platform", "The company describes a complete computing platform for AI "
     "spanning hardware, systems and software.", "Breadth may make it harder to replace.",
     ["P6"], "partly", "The filing describes the platform; it cannot show that rivals are unable "
     "to match it."),
    ("bear", "Margin stepped down", "Gross margin was {F167} in FY2026, a change of {F226}.",
     "Part of the decline came from an inventory and purchase obligation charge.",
     ["F167", "F226", "P12"], "supported", "Both the figures and the filing's explanation agree."),
    ("bear", "Inventory outpaced sales", "Inventory grew {F222} in FY2026, against revenue growth "
     "of {F216}.", "More capital is exposed if demand turns.", ["F222", "F216"], "supported",
     "Both growth rates are reported."),
    ("bear", "Export limits could cost share", "The company says restrictions may accelerate "
     "adoption of competing technologies.", "Lost market access may prove permanent.", ["P4"],
     "unsupported", "The filing states a possibility; nothing shows share has been lost."),
]
claims = []
for side, title, statement, why, ids, ruling, note in SAMPLES:
    checked = check_claim(Claim(title=title, statement=statement, implication=why,
                                evidence_ids=ids, topic="growth"), pack)
    assert not checked.rejected, (title, checked.issues)
    claims.append(dict(side=side, title=title, text=checked.text, why=why,
                       ids=checked.claim.evidence_ids, ruling=ruling, note=note,
                       kind=checked.claim.kind.replace("_", " ")))


def fact_view(f):
    s = f.sources[0]
    return dict(label=f.label, value=f.display, period=f.period, form=s.form, filed=str(s.filed),
                concept="" if f.formula else s.concept, formula=f.formula,
                accession=s.accession, url=s.url)


charts = []
views = {i: fact_view(f) for i, f in facts.items()}
for title, metric in (("Revenue", "revenue"), ("Gross margin", "gross_margin"),
                      ("Free cash flow", "free_cash_flow"), ("Net cash", "net_cash")):
    series = [f for p in fin.annual_periods if (f := fin.get(metric, p))]
    views.update({f.id: fact_view(f) for f in series})
    charts.append(dict(title=title, points=[
        dict(id=f.id, period=f.period, value=f.value, display=f.display) for f in series]))

quote_rows = []
if market:
    quote_rows.append((f"Close {market.as_of:%d %b} · Yahoo", f"${market.price:,.2f}"))
    if market.market_cap:
        quote_rows.append(("Market value", f"${market.market_cap / 1e12:,.2f}T"))
    if market.trailing_pe:
        quote_rows.append(("Trailing P/E", f"{market.trailing_pe:.1f}x"))

passages = {p.id: dict(section=p.section, kind=p.kind, text=p.text, filed=str(p.source.filed),
                       accession=p.source.accession,
                       url=f"{p.source.url}#:~:text="
                       + quote(" ".join(p.text.split()[:7]), safe=""))
            for p in pack.passages}
rev, growth = facts["F143"], facts["F216"]
data = dict(
    company=dict(name=pack.company.name.title().replace("Nvidia", "NVIDIA"), ticker="NVDA",
                 exchange=pack.company.exchange, industry=pack.company.industry),
    latest=f"{max(d.filed for d in pack.documents):%d %b %Y}", quote=quote_rows, charts=charts,
    claims=claims, facts=views, passages=passages,
    documents=[dict(form=d.form, filed=str(d.filed), url=d.url, name=d.concept)
               for d in pack.documents],
    risks=[("Inventory growing faster than revenue", "High", "Reported figures",
            ["F222", "F216"]),
           ("Revenue concentrated in few customers", "High", "Company disclosure", ["P5", "P15"]),
           ("Export restrictions", "Medium", "Company disclosure", ["P4"]),
           ("Lower gross margin than the prior year", "Medium", "Reported figures",
            ["F167", "F226"])],
    report=f"Revenue was {rev.display} in {rev.period}, up {growth.display} on the year before. "
           f"Gross margin was {facts['F167'].display} and free cash flow {facts['F171'].display}.")

page = (HERE / "page.html").read_text()
page = page.replace("__SCRIPT__", (HERE / "page.js").read_text())
page = page.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
(ROOT / "docs/preview.html").write_text(page)
print("wrote docs/preview.html", len(page), "bytes")
