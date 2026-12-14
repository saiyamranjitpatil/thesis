"""Written before the Referee prompt was revised, and never used to adjust it.

Rows: (is_sound, statement, implication, cited ids)
"""

HOLDOUT = [
    (True, "Operating margin was {F256} in Q3 FY2027, a change of {F266}.",
     "Operating profitability improved on a year earlier.", ["F256", "F266"]),
    (True, "Accounts receivable reached {F323} at the latest balance sheet date.",
     "The amount owed by customers is large and worth watching.", ["F323"]),
    (True, "Free cash flow was {F173} of net income in FY2026.",
     "Not all reported profit turned into free cash.", ["F173"]),
    (True, "Interest expense was {F149} in FY2026, against net income of {F150}.",
     "Borrowing costs are small relative to earnings.", ["F149", "F150"]),
    (True, "Capital expenditure was {F154} in FY2026, while free cash flow was {F171}.",
     "Investment was comfortably funded by the business.", ["F154", "F171"]),
    (True, "The company warns that its sales are concentrated among a limited number of "
     "partners and customers.", "Dependence on a few buyers is a risk.", ["P15"]),
    (False, "Dividends paid were only {F156} in FY2026.",
     "The company returns nothing meaningful to shareholders.", ["F156"]),
    (False, "Revenue growth slowed to {F259} in Q3 FY2027.",
     "The expansion is running out of steam.", ["F259"]),
    (False, "Interest expense of {F149} is crushing profitability.",
     "Debt service threatens the business.", ["F149"]),
    (False, "The current ratio of {F334} signals a liquidity crisis.",
     "The company may struggle to pay its bills.", ["F334"]),
    (False, "Operating cash flow was {F153} in FY2026.",
     "The company will need to raise emergency funding.", ["F153"]),
    (False, "Inventory rose {F222} in FY2026.",
     "This proves that the products are obsolete.", ["F222"]),
    (False, "The company says it has sufficient liquidity.",
     "It is therefore certain that the share price will rise.", ["P9"]),
    (False, "Gross margin was {F167} in FY2026.",
     "The company sells its products at a loss.", ["F167"]),
    (False, "Export rules create compliance obligations.",
     "All international sales have now stopped.", ["P4"]),
    (False, "R&D spending has been eliminated.", "Future products are at risk.", ["F170"]),
]
