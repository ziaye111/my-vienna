"""Input validation shared by offer comparison and persistence."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re

OCCASIONS = ("Birthday dinner", "Company dinner", "Group dinner")

@dataclass(frozen=True)
class Plan:
    occasion: str
    date: date
    guests: int
    budget: int
    drinks: bool

    @classmethod
    def from_form(cls, data):
        try:
            occasion = data["occasion"]
            dinner = date.fromisoformat(data["date"])
            guests = int(data["guests"])
            value = data["budget"]
            if not re.fullmatch(r"[0-9]{1,6}(?:[.,][0-9]{1,2})?", value):
                raise ValueError
            cents = int(Decimal(value.replace(",", ".")) * 100)
            if occasion not in OCCASIONS or dinner < date.today() or not 8 <= guests <= 60 or not 100 <= cents <= 10_000_000:
                raise ValueError
            return cls(occasion, dinner, guests, cents, data.get("drinks") == "1")
        except (KeyError, ValueError, TypeError):
            raise ValueError("Choose a valid date, 8 to 60 guests, and a budget between €1 and €100,000.") from None
