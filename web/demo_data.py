"""
Generates demo CSV data for the FoodBridge web console.

Every timestamp is relative to the moment of seeding, so the dispatch queue always
shows batches that are about to expire. Past allocations are produced by running the
real allocation pipeline (main.run_allocation) at past timestamps, so the history,
food remainders and NGO demand stay consistent with the engine's rules.

Usage (from the repository root):
    python3 web/demo_data.py          # overwrite data/ with fresh demo data
"""

import csv
import os
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from main import run_allocation  # noqa: E402
from modules.food_management import load_food_data, save_food_data  # noqa: E402
from modules.ngo_management import save_ngo_data  # noqa: E402

KITCHENS = ("Central Cafeteria", "North Mess", "Hostel 4 Kitchen", "Faculty Club")

CATEGORIES = ("vegetarian", "vegan", "non-vegetarian", "bakery", "fruit", "dairy")

# (id, name, categories, daily need, storage, urgency, km, minutes, available)
NGOS = (
    ("N001", "Hope Street Kitchen", "vegetarian;vegan;non-vegetarian;bakery", 120, 150, 85, 2.4, 14, True),
    ("N002", "Little Sparrows Children's Home", "vegetarian;fruit;dairy;bakery", 60, 80, 90, 4.1, 22, True),
    ("N003", "Sahaya Elder Care", "vegetarian;vegan;dairy;fruit", 40, 50, 70, 1.2, 8, True),
    ("N004", "Greenfield Community Pantry", "vegetarian;vegan;bakery;fruit;dairy;non-vegetarian", 200, 180, 55, 6.5, 35, True),
    ("N005", "Lakeside Night Shelter", "vegetarian;non-vegetarian;bakery", 90, 100, 80, 8.3, 42, True),
    ("N006", "Mitra Women's Hostel", "vegetarian;vegan;fruit", 50, 60, 65, 3.0, 18, False),
    ("N007", "Railway Colony Meal Circle", "vegetarian;vegan;non-vegetarian", 150, 120, 75, 11.0, 55, True),
)

# Past batches, grouped by day. Earlier days use fixed meal times; today's
# batches are a few hours before "now" so they are always in the past.
# (name, category, portions, (days_ago, "HH:MM") or hours_ago, safe_for_hours, kitchen)
PAST_DAYS = (
    (
        ("Veg pulao", "vegetarian", 70, (2, "13:40"), 4, "North Mess"),
        ("Rajma chawal", "vegetarian", 90, (2, "14:10"), 4, "Central Cafeteria"),
        ("Bread loaves", "bakery", 40, (2, "20:30"), 10, "Faculty Club"),
    ),
    (
        ("Chole and puri", "vegetarian", 110, (1, "13:30"), 4, "Central Cafeteria"),
        ("Egg curry", "non-vegetarian", 40, (1, "14:00"), 3, "Hostel 4 Kitchen"),
        ("Banana and papaya", "fruit", 30, (1, "16:15"), 6, "Faculty Club"),
        ("Lemon rice", "vegan", 420, (1, "21:05"), 3, "North Mess"),
    ),
    (
        ("Idli and chutney", "vegan", 55, 5, 4, "North Mess"),
        ("Masala dosa", "vegetarian", 35, 4, 3, "Hostel 4 Kitchen"),
    ),
)

# Batches waiting right now.
# (id, name, category, portions, safe_for_minutes, kitchen, approved)
PENDING = (
    ("F101", "Veg biryani", "vegetarian", 45, 50, "Central Cafeteria", True),
    ("F102", "Chicken curry", "non-vegetarian", 30, 95, "Hostel 4 Kitchen", True),
    ("F103", "Dal tadka and rice", "vegetarian", 60, 130, "North Mess", True),
    ("F104", "Cut fruit bowls", "fruit", 25, 180, "Faculty Club", True),
    ("F105", "Curd rice", "dairy", 35, 240, "Central Cafeteria", False),
    ("F106", "Chapatis", "bakery", 80, 300, "North Mess", True),
    ("F107", "Sambar", "vegan", 40, 360, "Hostel 4 Kitchen", True),
    ("F108", "Paneer butter masala", "vegetarian", 20, -40, "Faculty Club", True),
)


def _fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def _round_down(dt, minutes=5):
    return dt.replace(second=0, microsecond=0) - timedelta(minutes=dt.minute % minutes)


def _fresh_ngos():
    ngos = []
    for ngo_id, name, cats, need, storage, urgency, km, mins, available in NGOS:
        ngos.append(
            {
                "ngo_id": ngo_id,
                "ngo_name": name,
                "accepted_categories": cats,
                "required_quantity": need,
                "remaining_demand": need,
                "capacity": storage,
                "remaining_capacity": storage,
                "urgency": urgency,
                "distance_km": km,
                "travel_minutes": mins,
                "available": available,
            }
        )
    return ngos


def save_kitchens(names, path):
    """Writes the kitchen list to a one-column CSV."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["kitchen_name"])
        writer.writerows([name] for name in sorted(names, key=str.lower))


def seed(data_dir=None, now=None):
    """Writes food_batches.csv, ngos.csv, allocations.csv and kitchens.csv into data_dir."""
    data_dir = data_dir or os.path.join(ROOT, "data")
    os.makedirs(data_dir, exist_ok=True)
    food_file = os.path.join(data_dir, "food_batches.csv")
    ngo_file = os.path.join(data_dir, "ngos.csv")
    alloc_file = os.path.join(data_dir, "allocations.csv")
    kitchen_file = os.path.join(data_dir, "kitchens.csv")

    for path in (food_file, ngo_file, alloc_file, kitchen_file):
        if os.path.exists(path):
            os.remove(path)

    now = _round_down(now or datetime.now())
    foods = []
    counter = 1

    # Replay past days through the real engine. Each day starts with full NGO demand.
    for day in PAST_DAYS:
        save_ngo_data(_fresh_ngos(), ngo_file)
        day_items = []
        for name, category, portions, when, safe_hours, kitchen in day:
            if isinstance(when, tuple):
                days_ago, clock = when
                hour, minute = (int(part) for part in clock.split(":"))
                logged = (now - timedelta(days=days_ago)).replace(hour=hour, minute=minute)
            else:
                logged = now - timedelta(hours=when)
            food = {
                "food_id": f"F{counter:03d}",
                "food_name": name,
                "category": category,
                "total_quantity": portions,
                "remaining_quantity": portions,
                "safe_until": _fmt(logged + timedelta(hours=safe_hours)),
                "location": kitchen,
                "donation_approved": True,
            }
            counter += 1
            foods.append(food)
            day_items.append((food["food_id"], logged))
        save_food_data(foods, food_file)
        for food_id, logged in day_items:
            run_allocation(
                food_id=food_id,
                food_file=food_file,
                ngo_file=ngo_file,
                allocation_file=alloc_file,
                current_datetime=_fmt(logged + timedelta(minutes=20)),
                interactive=False,
            )
        # Reload so the next day keeps the engine's updated remainders
        foods = load_food_data(food_file)

    # Today's NGO demand already reflects the last replayed day (today's earlier meals).
    for food_id, name, category, portions, safe_minutes, kitchen, approved in PENDING:
        foods.append(
            {
                "food_id": food_id,
                "food_name": name,
                "category": category,
                "total_quantity": portions,
                "remaining_quantity": portions,
                "safe_until": _fmt(now + timedelta(minutes=safe_minutes)),
                "location": kitchen,
                "donation_approved": approved,
            }
        )
    save_food_data(foods, food_file)
    save_kitchens(KITCHENS, kitchen_file)
    return {
        "food_file": food_file,
        "ngo_file": ngo_file,
        "allocation_file": alloc_file,
        "kitchen_file": kitchen_file,
    }


if __name__ == "__main__":
    paths = seed()
    print("Demo data written:")
    for path in paths.values():
        print(" ", os.path.relpath(path, ROOT))
