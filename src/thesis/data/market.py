"""Price and valuation from Yahoo Finance. Display only: never shown to the agents.

yfinance is unofficial and can break, so every failure degrades to "unavailable".
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class Market(BaseModel):
    price: float
    as_of: date
    market_cap: float | None = None
    trailing_pe: float | None = None
    history: list[tuple[date, float]] = []


def load_market(ticker: str) -> Market | None:
    try:
        import yfinance

        stock = yfinance.Ticker(ticker.strip().upper().replace(".", "-"))
        closes = stock.history(period="1y")["Close"].dropna()
        if closes.empty:
            return None
        try:
            info = stock.info
        except Exception:  # the quote summary fails more often than price history
            info = {}
        return Market(
            price=float(closes.iloc[-1]), as_of=closes.index[-1].date(),
            market_cap=info.get("marketCap"), trailing_pe=info.get("trailingPE"),
            history=[(stamp.date(), float(value)) for stamp, value in closes.items()])
    except Exception:  # third-party library: any error means the same thing to us
        return None
