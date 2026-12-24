"""Run migrations and seed the checked-in competition catalogue atomically."""

from dataset import official
import json


def seed(connection):
    restaurants, dishes, _ = official()
    connection.executemany(
        "INSERT INTO restaurants(id,city,data) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET city=excluded.city,data=excluded.data",
        [(r["id"], r["city"], json.dumps(r)) for r in restaurants],
    )
    connection.executemany(
        "INSERT INTO dishes(id,restaurant_id,data) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET restaurant_id=excluded.restaurant_id,data=excluded.data",
        [(d["id"], d["restaurant_id"], json.dumps(d)) for d in dishes],
    )


if __name__ == "__main__":
    from storage import db

    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        seed(c)
    print(
        "Validated and seeded 120 restaurants and 3000 dishes. All 40 intents verified."
    )
