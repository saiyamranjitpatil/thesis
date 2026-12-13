"""Tiny synthetic SEC payloads so tests run offline."""

from thesis.models import Company

COMPANY = Company(ticker="TEST", cik=1, name="Test Corp", sic="3674")


def row(start, end, val, filed, accn, form="10-K", fy=None, fp="FY"):
    data = {"end": end, "val": val, "filed": filed, "accn": accn, "form": form,
            "fy": fy or int(end[:4]), "fp": fp}
    if start:
        data["start"] = start
    return data


def year(y, val, filed=None, accn=None, **kw):
    return row(f"{y}-01-01", f"{y}-12-31", val, filed or f"{y + 1}-02-15",
               accn or f"0000-{y}", fy=kw.pop("fy", y), **kw)


def instant(y, val, **kw):
    return row(None, f"{y}-12-31", val, f"{y + 1}-02-15", f"0000-{y}", **kw)


def payload(**concepts):
    return {"facts": {"us-gaap": {
        name: {"units": {"USD": rows}} for name, rows in concepts.items()}}}
