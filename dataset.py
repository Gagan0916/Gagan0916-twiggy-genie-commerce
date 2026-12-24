"""Validate the immutable competition inputs before building runtime or SQL indexes."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from functools import lru_cache

ROOT = Path(__file__).parent
CITIES = {"Bengaluru", "Delhi", "Chennai", "Hyderabad", "Pune", "Mumbai"}
ALLERGENS = {"peanut", "tree_nut", "gluten", "soy", "dairy", "shellfish", "egg"}


def require(ok, source):
    if not ok:
        raise ValueError(f"Invalid official dataset record: {source}")


def validate(restaurants, dishes, intents):
    require(
        len(restaurants) == 120
        and {r["id"] for r in restaurants} == {f"R{i:03}" for i in range(1, 121)},
        "restaurant IDs",
    )
    require({r["city"] for r in restaurants} == CITIES, "cities")
    require(
        len(dishes) == 3000
        and {d["id"] for d in dishes} == {f"D{i:04}" for i in range(1, 3001)},
        "dish IDs",
    )
    require(
        Counter(d["restaurant_id"] for d in dishes)
        == {r["id"]: 25 for r in restaurants},
        "menu foreign keys or count",
    )
    require(
        len(intents) == 40
        and len({i["id"] for i in intents}) == 40
        and all(
            i["profile"]["city"] in CITIES and i["text"] and i["expect"]
            for i in intents
        ),
        "intents",
    )
    for r in restaurants:
        require(
            r["name"]
            and r["cuisine"]
            and r["open_hours"]
            and isinstance(r["description"], str)
            and -90 <= r["lat"] <= 90
            and -180 <= r["lng"] <= 180
            and 0 <= r["rating"] <= 5
            and 1 <= r["price_band"] <= 4
            and type(r["is_open"]) is bool,
            r["id"],
        )
    for d in dishes:
        require(
            d["name"]
            and 0 < d["price"]
            and d["prep_minutes"] > 0
            and 0 <= d["rating"] <= 5
            and 0 <= d["spice_level"] <= 5
            and d["veg_type"] in {"veg", "egg", "nonveg"}
            and type(d["jain_friendly"]) is bool
            and isinstance(d["allergens"], list)
            and set(d["allergens"]) <= ALLERGENS,
            d["id"],
        )


@lru_cache
def official():
    for line in (ROOT / "docs/official.sha256").read_text().splitlines():
        expected, filename = line.split()
        require(
            hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == expected,
            filename,
        )
    data = [
        json.loads((ROOT / "twiggy_genie_v1" / (name + ".json")).read_text())
        for name in ("restaurants", "dishes", "intents")
    ]
    validate(*data)
    return data


if __name__ == "__main__":
    print([len(records) for records in official()])
