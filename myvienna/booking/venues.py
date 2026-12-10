"""Fictional offers and pure pricing logic. Currency is stored in cents."""
VENUES = (
    dict(id="courtyard", name="Courtyard Table", district="7th district", minimum=8, maximum=30,
         meal=4200, fee=4800, deposit=15000, includes_drink=True, availability="Example: available"),
    dict(id="lantern", name="Lantern Room", district="2nd district", minimum=10, maximum=42,
         meal=4400, fee=9600, deposit=20000, includes_drink=False, availability="Example: awaiting reply"),
    dict(id="terrace", name="Terrace House", district="3rd district", minimum=24, maximum=60,
         meal=4100, fee=15200, deposit=30000, includes_drink=True, availability="Example: awaiting reply"),
)
PHOTOGRAPHY = 12000

def compare(guests, budget, include_drinks):
    quotes = []
    for venue in VENUES:
        if not venue["minimum"] <= guests <= venue["maximum"]:
            continue
        total = guests * venue["meal"] + venue["fee"]
        uncertain = include_drinks and not venue["includes_drink"]
        status = "Over budget" if total > budget else "Drinks not priced" if uncertain else "Within budget"
        quotes.append(dict(venue, total=total, budget_status=status))
    return sorted(quotes, key=lambda quote: quote["total"])
