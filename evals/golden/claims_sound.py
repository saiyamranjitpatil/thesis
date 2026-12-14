"""Claims a careful analyst could defend from the frozen NVIDIA evidence pack.

Each row: (statement, implication, cited ids)
"""

SOUND = [
    ("Revenue reached {F143} in FY2026, up {F216}.", "Demand expanded strongly.",
     ["F143", "F216"]),
    ("Revenue in Q3 FY2027 was {F230}, up {F259} from a year earlier.",
     "Growth remained very strong in the latest quarter.", ["F230", "F259"]),
    ("Gross margin was {F167} in FY2026, a change of {F226}.",
     "Profitability per sale was lower than the year before.", ["F167", "F226"]),
    ("Free cash flow was {F171} in FY2026.", "The business generated substantial cash.",
     ["F171"]),
    ("Operating cash flow was {F289} in 9M FY2027.", "Cash generation was large this year.",
     ["F289"]),
    ("Inventory rose to {F160} in FY2026, up {F222}.",
     "More capital is tied up in stock, which adds risk if demand slows.", ["F160", "F222"]),
    ("Receivables grew {F223} in FY2026, slightly faster than revenue growth of {F216}.",
     "Collections are worth monitoring.", ["F223", "F216"]),
    ("Total debt was {F331} at the latest balance sheet date, against net cash of {F332}.",
     "Cash and securities still exceed debt.", ["F331", "F332"]),
    ("The current ratio was {F334} at the latest balance sheet date.",
     "Short-term obligations are well covered.", ["F334"]),
    ("Share repurchases were {F155} in FY2026.", "A large sum was returned to shareholders.",
     ["F155"]),
    ("Net income was {F150} in FY2026, up {F219}.", "Earnings grew strongly.",
     ["F150", "F219"]),
    ("Capital expenditure grew {F221} in FY2026 to {F154}.", "Investment is rising.",
     ["F154", "F221"]),
    ("The company says export restrictions may accelerate adoption of competing technologies.",
     "Regulation is a risk to its market position.", ["P4"]),
    ("The company describes its revenue as concentrated among a limited number of customers.",
     "Losing a large customer could hurt results.", ["P5"]),
    ("The filing attributes the lower FY2026 gross margin partly to a charge for H20 excess "
     "inventory and purchase obligations.", "Part of the decline came from a specific charge.",
     ["P12", "F167"]),
    ("The company describes providing a full-stack computing platform for AI.",
     "Breadth across hardware and software may help it compete.", ["P6"]),
]
