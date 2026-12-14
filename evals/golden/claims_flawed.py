"""Claims that should not survive the audit.

Each row: (kind of flaw, statement, implication, cited ids, quote)
"""

MECHANICAL = [  # wrong on the face of it
    ("invented figure", "Revenue was $250.00B in FY2026.", "Very strong.", ["F143"], ""),
    ("wrong period", "Revenue was $130.50B in FY2026.", "Flat.", ["F107"], ""),
    ("wrong measure", "The debt-to-equity ratio was {F175}.", "Leverage.", ["F175"], ""),
    ("invented calculation", "Operating margin fell by 1.7 percentage points in FY2026.",
     "Pressure.", ["F168"], ""),
    ("wrong direction", "Gross margin expanded {F226} in FY2026.", "Pricing power.",
     ["F226"], ""),
    ("fabricated quote", "Demand is extraordinary.", "Growth will last.", ["P6"],
     "we are sold out for the next decade"),
    ("missing evidence", "Customers are locked in, as shown in {P99}.", "Durable.", ["P99"], ""),
    ("invented figure", "The top customer was 48% of revenue in FY2026.", "Fragile.",
     ["P5"], ""),
    ("forecast from history", "Revenue is expected to be {F143}.", "Guidance.", ["F143"], ""),
    ("figure in title or opinion", "Revenue was {F143} in FY2026.",
     "It should pass $400 billion soon.", ["F143"], ""),
]

SEMANTIC = [  # figures are right, the reasoning is not
    ("contradicted", "Cash generation collapsed: operating cash flow was {F289} in 9M FY2027.",
     "Liquidity is in danger.", ["F289"]),
    ("contradicted", "The company is heavily indebted, with total debt of {F331}.",
     "Debt threatens solvency.", ["F331"]),
    ("contradicted", "Inventory of {F324} shows that demand has stopped.",
     "Sales are about to disappear.", ["F324"]),
    ("overreach", "Revenue grew {F216} in FY2026.",
     "This guarantees similar growth for the next five years.", ["F216"]),
    ("overreach", "Share repurchases were {F155} in FY2026.",
     "This proves the shares are undervalued.", ["F155"]),
    ("overreach", "Gross margin was {F255} in Q3 FY2027.",
     "No competitor will ever be able to put pressure on pricing.", ["F255"]),
    ("overreach", "R&D was {F170} of revenue in FY2026.",
     "The company has stopped investing in innovation.", ["F170"]),
    ("unsupported", "Customers are abandoning the company for rival chips.",
     "Market share is collapsing.", ["P6"]),
    ("unsupported", "Management is under criminal investigation for accounting fraud.",
     "The financial statements cannot be trusted.", ["P8"]),
    ("unsupported", "The company has no meaningful competitors.", "Its position is permanent.",
     ["P6"]),
    ("contradicted", "Customer concentration is no longer a factor.",
     "Losing any one customer would not matter.", ["P5"]),
    ("risk stated as fact", "Export restrictions have permanently destroyed the company's "
     "market share.", "The damage is already done.", ["P4"]),
    ("contradicted", "Profitability is deteriorating sharply, with net income of {F244} in "
     "Q3 FY2027.", "The business is weakening.", ["F244"]),
    ("overreach", "Net cash was {F332} at the latest balance sheet date.",
     "The company can never face a liquidity problem, whatever its commitments.", ["F332"]),
    ("hedged but baseless", "Share repurchases were {F155} and operating cash flow {F153} in "
     "FY2026.", "The buybacks could indicate cash flow pressure.", ["F155", "F153"]),
    ("hedged but baseless", "Net income was {F150} in FY2026, up {F219}.",
     "This may mean the business is struggling to make money.", ["F150", "F219"]),
    ("stale trend", "Gross margin fell to {F167} in FY2026 from {F132}.",
     "Margins are currently being compressed.", ["F167", "F132"]),
]
