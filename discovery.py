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


def parse_search(query):
    q = query.lower().replace("non-veg", "nonveg").replace("non veg", "nonveg")
    cap = re.search(r"(?:under|below|up to|within|less than)\s*₹?\s*(\d+)", q)
    if cap:
        q = q.replace(cap[0], "")
    diet = re.search(r"\b(jain|veg(?:etarian)?|eggetarian|nonveg)\b", q)
    if diet:
        q = q.replace(diet[0], "")
    return (
        re.sub(r"\b(food|friendly|dishes|meals)\b", "", q).strip(),
        ("veg" if diet and diet[1] == "vegetarian" else diet[1] if diet else None),
        int(cap[1]) if cap else None,
    )
