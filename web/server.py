"""
FoodBridge web console: a small standard-library HTTP server over the existing modules.

Run from the repository root:
    python3 web/server.py            # http://127.0.0.1:8000
    python3 web/server.py --port 9000 --reset

The server reads and writes the same CSV files as the CLI (data/*.csv). If they do not
exist yet, demo data is generated on start (see web/demo_data.py).
"""

import argparse
import csv
import json
import mimetypes
import os
import re
import sys
import threading
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(WEB_DIR, "static")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if WEB_DIR not in sys.path:
    sys.path.insert(0, WEB_DIR)

import demo_data  # noqa: E402
from main import run_allocation  # noqa: E402
from modules.allocation_engine import allocate_food  # noqa: E402
from modules.eligibility import (  # noqa: E402
    filter_eligible_ngos,
    get_accepted_category_set,
    parse_datetime_value,
)
from modules.food_management import (  # noqa: E402
    load_food_data,
    parse_bool,
    parse_quantity,
    register_food,
    save_food_data,
)
from modules.ngo_management import (  # noqa: E402
    load_ngo_data,
    parse_number,
    register_ngo,
    save_ngo_data,
)
from modules.priority_calculator import (  # noqa: E402
    DEMAND_WEIGHT,
    DISTANCE_WEIGHT,
    URGENCY_WEIGHT,
    calculate_demand_score,
    calculate_distance_score,
    rank_ngos,
)
from modules.report import get_unallocated_reasons, load_allocation_data  # noqa: E402

DATA_DIR = os.path.join(ROOT, "data")
FOOD_FILE = os.path.join(DATA_DIR, "food_batches.csv")
NGO_FILE = os.path.join(DATA_DIR, "ngos.csv")
ALLOCATION_FILE = os.path.join(DATA_DIR, "allocations.csv")
KITCHEN_FILE = os.path.join(DATA_DIR, "kitchens.csv")

# One writer at a time: the CSV modules rewrite whole files.
LOCK = threading.Lock()

URGENT_MINUTES = 120


class ApiError(Exception):
    def __init__(self, message, status=HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


def _now():
    return datetime.now().replace(second=0, microsecond=0)


def _fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def _next_id(prefix, existing):
    highest = 0
    for value in existing:
        match = re.fullmatch(rf"{prefix}(\d+)", value)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}{highest + 1:03d}"


def _ineligibility_reason(food, ngo, now, safe_until):
    """Mirrors modules.eligibility.is_ngo_eligible, returning the first failed rule."""
    if str(food["category"]).strip().lower() not in get_accepted_category_set(ngo["accepted_categories"]):
        return f"Does not take {food['category']}"
    if ngo["remaining_demand"] <= 0:
        return "Today's need is already met"
    if ngo["remaining_capacity"] <= 0:
        return "No storage space left"
    if not ngo["available"]:
        return "Not taking pickups today"
    arrival = now + timedelta(minutes=ngo["travel_minutes"])
    if arrival > safe_until:
        late = int((arrival - safe_until).total_seconds() // 60)
        return f"Would arrive {late} min after the safe time"
    return None


def _score_parts(ngo):
    urgency = parse_number(ngo["urgency"], "urgency")
    demand = calculate_demand_score(ngo)
    distance = calculate_distance_score(ngo)
    return {
        "urgency": round(URGENCY_WEIGHT * urgency, 2),
        "demand": round(DEMAND_WEIGHT * demand, 2),
        "distance": round(DISTANCE_WEIGHT * distance, 2),
    }


def _food_view(food, ngos, now, allocated_by_food):
    safe_until = parse_datetime_value(food["safe_until"], "safe_until")
    minutes_left = int((safe_until - now).total_seconds() // 60)
    if food["remaining_quantity"] <= 0:
        status = "distributed"
    elif minutes_left <= 0:
        status = "expired"
    elif not food["donation_approved"]:
        status = "awaiting_approval"
    else:
        status = "ready"

    eligible = []
    if status in ("ready", "awaiting_approval"):
        approved_copy = dict(food, donation_approved=True)
        eligible = filter_eligible_ngos(approved_copy, ngos, current_datetime=now)

    view = dict(food)
    view.update(
        {
            "minutes_left": minutes_left,
            "status": status,
            "urgent": status == "ready" and minutes_left <= URGENT_MINUTES,
            "eligible_count": len(eligible),
            "allocated_quantity": allocated_by_food.get(food["food_id"], 0),
        }
    )
    return view


def build_state():
    now = _now()
    foods = load_food_data(FOOD_FILE)
    ngos = load_ngo_data(NGO_FILE)
    allocations = load_allocation_data(ALLOCATION_FILE)

    allocated_by_food = {}
    for rec in allocations:
        allocated_by_food[rec["food_id"]] = allocated_by_food.get(rec["food_id"], 0) + rec["quantity_allocated"]

    food_views = [_food_view(f, ngos, now, allocated_by_food) for f in foods]

    ranked = {n["ngo_id"]: n["priority_score"] for n in rank_ngos(ngos)}
    ngo_views = []
    for ngo in ngos:
        view = dict(ngo)
        view["categories"] = ngo["accepted_categories"].split(";")
        view["priority_score"] = ranked.get(ngo["ngo_id"])
        ngo_views.append(view)

    week_start = now - timedelta(days=7)
    rescued = 0
    for rec in allocations:
        if parse_datetime_value(rec["allocation_time"], "allocation_time") >= week_start:
            rescued += rec["quantity_allocated"]
    lost = 0
    for f in food_views:
        if f["status"] == "expired":
            safe_until = parse_datetime_value(f["safe_until"], "safe_until")
            if safe_until >= week_start:
                lost += f["remaining_quantity"]

    return {
        "now": _fmt(now),
        "foods": food_views,
        "ngos": ngo_views,
        "allocations": allocations,
        "summary": {
            "rescued_week": rescued,
            "lost_week": lost,
            "waiting": sum(f["remaining_quantity"] for f in food_views if f["status"] in ("ready", "awaiting_approval")),
            "urgent": sum(1 for f in food_views if f["urgent"]),
            "ngos_available": sum(1 for n in ngos if n["available"]),
            "ngos_total": len(ngos),
        },
        "weights": {"urgency": URGENCY_WEIGHT, "demand": DEMAND_WEIGHT, "distance": DISTANCE_WEIGHT},
        "kitchens": load_kitchens(foods),
        "categories": list(demo_data.CATEGORIES),
    }


def _find_food(food_id):
    foods = load_food_data(FOOD_FILE)
    for food in foods:
        if food["food_id"] == food_id:
            return food, foods
    raise ApiError(f"Food batch {food_id} was not found.", HTTPStatus.NOT_FOUND)


def preview_allocation(food_id):
    """Runs eligibility, ranking and the greedy allocation without saving anything."""
    now = _now()
    food, _ = _find_food(food_id)
    ngos = load_ngo_data(NGO_FILE)
    safe_until = parse_datetime_value(food["safe_until"], "safe_until")

    eligible = filter_eligible_ngos(food, ngos, current_datetime=now)
    ranked = rank_ngos(eligible)
    result = allocate_food(food, ranked)
    given = {a["ngo_id"]: a["quantity_allocated"] for a in result["allocations"]}

    plan = []
    for ngo in ranked:
        plan.append(
            {
                "ngo_id": ngo["ngo_id"],
                "ngo_name": ngo["ngo_name"],
                "priority_score": ngo["priority_score"],
                "parts": _score_parts(ngo),
                "quantity": given.get(ngo["ngo_id"], 0),
                "travel_minutes": ngo["travel_minutes"],
                "distance_km": ngo["distance_km"],
                "arrival": (now + timedelta(minutes=ngo["travel_minutes"])).strftime("%H:%M"),
                "remaining_demand": ngo["remaining_demand"],
                "remaining_capacity": ngo["remaining_capacity"],
            }
        )

    eligible_ids = {n["ngo_id"] for n in eligible}
    excluded = []
    for ngo in ngos:
        if ngo["ngo_id"] in eligible_ids:
            continue
        excluded.append(
            {
                "ngo_id": ngo["ngo_id"],
                "ngo_name": ngo["ngo_name"],
                "reason": _ineligibility_reason(food, ngo, now, safe_until) or "Not eligible",
            }
        )

    reasons = get_unallocated_reasons(food, ngos, eligible, result["remaining_food"], current_datetime=now)
    return {
        "food_id": food_id,
        "plan": plan,
        "excluded": excluded,
        "allocated": sum(given.values()),
        "remaining": result["remaining_food"],
        "reasons": reasons,
        "approved": food["donation_approved"],
    }


def dispatch(food_id):
    food, _ = _find_food(food_id)
    if not food["donation_approved"]:
        raise ApiError("Approve this batch before dispatching it.")
    result = run_allocation(
        food_id=food_id,
        food_file=FOOD_FILE,
        ngo_file=NGO_FILE,
        allocation_file=ALLOCATION_FILE,
        current_datetime=_fmt(_now()),
        interactive=False,
    )
    return {
        "allocations": result["allocations"],
        "remaining": result["remaining_food"],
    }


def create_food(body):
    foods = load_food_data(FOOD_FILE)
    safe_until = str(body.get("safe_until", "")).replace("T", " ").strip()
    total = parse_quantity(body.get("total_quantity"), "Portions")
    if total <= 0:
        raise ApiError("Portions must be more than 0.")
    record = {
        "food_id": _next_id("F", [f["food_id"] for f in foods]),
        "food_name": str(body.get("food_name", "")).strip(),
        "category": str(body.get("category", "")).strip().lower(),
        "total_quantity": total,
        "remaining_quantity": total,
        "safe_until": safe_until,
        "location": str(body.get("location", "")).strip(),
        "donation_approved": parse_bool(body.get("donation_approved", False)),
    }
    if parse_datetime_value(safe_until, "Safe until") <= _now():
        raise ApiError("Safe until must be later than now.")
    return register_food(record, FOOD_FILE)


def set_food_approval(food_id, approved):
    food, foods = _find_food(food_id)
    food["donation_approved"] = parse_bool(approved)
    save_food_data(foods, FOOD_FILE)
    return food


def create_ngo(body):
    ngos = load_ngo_data(NGO_FILE)
    categories = body.get("accepted_categories") or []
    if isinstance(categories, list):
        categories = ";".join(c.strip().lower() for c in categories if str(c).strip())
    need = parse_number(body.get("required_quantity"), "Portions needed today")
    storage = parse_number(body.get("capacity"), "Storage")
    record = {
        "ngo_id": _next_id("N", [n["ngo_id"] for n in ngos]),
        "ngo_name": str(body.get("ngo_name", "")).strip(),
        "accepted_categories": categories,
        "required_quantity": need,
        "remaining_demand": need,
        "capacity": storage,
        "remaining_capacity": storage,
        "urgency": parse_number(body.get("urgency"), "Urgency"),
        "distance_km": parse_number(body.get("distance_km"), "Distance"),
        "travel_minutes": parse_number(body.get("travel_minutes"), "Travel time"),
        "available": parse_bool(body.get("available", True)),
    }
    return register_ngo(record, NGO_FILE)


def load_kitchens(foods=None):
    """Kitchens saved in kitchens.csv plus any kitchen named on a food batch.

    Data folders made before kitchens.csv existed fall back to the demo kitchens.
    """
    if os.path.exists(KITCHEN_FILE):
        with open(KITCHEN_FILE, newline="", encoding="utf-8") as fh:
            saved = {row["kitchen_name"].strip() for row in csv.DictReader(fh) if row.get("kitchen_name", "").strip()}
    else:
        saved = set(demo_data.KITCHENS)
    if foods is None:
        foods = load_food_data(FOOD_FILE)
    return sorted(saved | {f["location"] for f in foods}, key=str.lower)


def create_kitchen(body):
    name = " ".join(str(body.get("kitchen_name", "")).split())
    if not name:
        raise ApiError("Kitchen name cannot be empty.")
    if len(name) > 60:
        raise ApiError("Kitchen name must be 60 characters or fewer.")
    kitchens = load_kitchens()
    if name.lower() in {k.lower() for k in kitchens}:
        raise ApiError(f"{name} is already on the list.", HTTPStatus.CONFLICT)
    demo_data.save_kitchens(kitchens + [name], KITCHEN_FILE)
    return {"kitchen_name": name}


def set_ngo_availability(ngo_id, available):
    ngos = load_ngo_data(NGO_FILE)
    for ngo in ngos:
        if ngo["ngo_id"] == ngo_id:
            ngo["available"] = parse_bool(available)
            save_ngo_data(ngos, NGO_FILE)
            return ngo
    raise ApiError(f"NGO {ngo_id} was not found.", HTTPStatus.NOT_FOUND)


ROUTES = (
    ("GET", r"/api/state", lambda m, b: build_state()),
    ("POST", r"/api/foods", lambda m, b: create_food(b)),
    ("POST", r"/api/foods/(\w+)/preview", lambda m, b: preview_allocation(m.group(1))),
    ("POST", r"/api/foods/(\w+)/dispatch", lambda m, b: dispatch(m.group(1))),
    ("POST", r"/api/foods/(\w+)/approval", lambda m, b: set_food_approval(m.group(1), b.get("approved"))),
    ("POST", r"/api/ngos", lambda m, b: create_ngo(b)),
    ("POST", r"/api/kitchens", lambda m, b: create_kitchen(b)),
    ("POST", r"/api/ngos/(\w+)/availability", lambda m, b: set_ngo_availability(m.group(1), b.get("available"))),
    ("POST", r"/api/demo/reset", lambda m, b: demo_data.seed(DATA_DIR) and {"ok": True}),
)


class Handler(BaseHTTPRequestHandler):
    server_version = "FoodBridge/1.0"

    def log_message(self, fmt, *args):  # quieter console
        if self.path.startswith("/api/"):
            sys.stderr.write("%s %s\n" % (self.command, self.path))

    def _send(self, status, payload, content_type="application/json; charset=utf-8"):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _api(self, method):
        path = urlparse(self.path).path
        for route_method, pattern, handler in ROUTES:
            match = re.fullmatch(pattern, path)
            if match and route_method == method:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(length) or b"{}") if length else {}
                    with LOCK:
                        result = handler(match, body)
                    self._send(HTTPStatus.OK, result)
                except ApiError as error:
                    self._send(error.status, {"error": str(error)})
                except (ValueError, RuntimeError) as error:
                    self._send(HTTPStatus.BAD_REQUEST, {"error": str(error)})
                return
        self._send(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            return self._api("GET")
        if path == "/":
            path = "/index.html"
        file_path = os.path.normpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not file_path.startswith(STATIC_DIR + os.sep) or not os.path.isfile(file_path):
            return self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain")
        content_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type.endswith("javascript"):
            content_type += "; charset=utf-8"
        with open(file_path, "rb") as fh:
            self._send(HTTPStatus.OK, fh.read(), content_type)

    def do_POST(self):
        self._api("POST")


def main():
    parser = argparse.ArgumentParser(description="FoodBridge web console")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reset", action="store_true", help="replace data/ with fresh demo data")
    args = parser.parse_args()

    if args.reset or not all(os.path.exists(p) for p in (FOOD_FILE, NGO_FILE)):
        demo_data.seed(DATA_DIR)
        print("Demo data written to data/")

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"FoodBridge console on http://{args.host}:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
