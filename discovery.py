"""Name matching with word-level typo tolerance and explicit price and diet filters."""

import re
from difflib import SequenceMatcher

SYNONYMS = {
    "biriyani": "biryani",
    "briyani": "biryani",
    "biryanis": "biryani",
    "dosai": "dosa",
    "dosas": "dosa",
    "curd": "yogurt",
    "rolls": "roll",
    "mithai": "dessert",
    "sweets": "dessert",
    "puchka": "pani puri",
    "golgappa": "pani puri",
    "idly": "idli",
    "gobi": "cauliflower",
    "murgh": "chicken",
}


def words(text):
    return " ".join(
        SYNONYMS.get(t, t) for t in re.findall("[a-z0-9]+", text.casefold())
    ).split()


def matches(query, name):
    if not query:
        return True
    if not words(query):
        return False
    target = words(name)
    return all(
        any(
            t in word
            or len(t) >= 5
            and abs(len(word) - len(t)) <= 1
            and SequenceMatcher(None, t, word).ratio() >= 0.82
            for word in target
        )
        for t in words(query)
    )


_BOUND = r"under|below|up to|within|less than"
_TIME = re.compile(rf"\b(?:({_BOUND}|in)\s*)?(\d+)\s*(?:minutes?|mins?)\b")
_CURRENCY = r"(?:₹|rs\.?|inr)"
_PRICE = re.compile(
    rf"(?:\b({_BOUND}|budget)\s*{_CURRENCY}?|₹|\b(?:rs\.?|inr))"
    r"\s*(\d+)\b(?:\s*rupees?\b)?"
)


def search_limits(text):
    """Consume minute expressions before prices, regardless of clause order."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower())

    def extract(pattern, source):
        bounds = []

        def consume(match):
            strict = match[1] in ("under", "below", "less than")
            bounds.append(int(match[2]) - int(strict))
            return " "

        rest = pattern.sub(consume, source)
        return rest, min(bounds, default=None)

    text, minutes = extract(_TIME, text)
    text, price = extract(_PRICE, text)
    return text, price, minutes


def parse_search(query):
    q, price, minutes = search_limits(query)
    q = re.sub(r"\bnon[ -]?veg(?:etarian)?\b", "nonveg", q)
    diet = re.search(r"\b(jain|veg(?:etarian)?|eggetarian|nonveg)\b", q)
    if diet:
        q = q.replace(diet[0], "")
    return (
        re.sub(r"\b(food|friendly|dishes|meals?|and|in)\b", "", q).strip(" ,."),
        ("veg" if diet and diet[1] == "vegetarian" else diet[1] if diet else None),
        price,
        minutes,
    )
