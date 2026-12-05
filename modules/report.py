import csv
import os
from datetime import datetime, timedelta

from modules.eligibility import get_accepted_category_set, parse_datetime_value
from modules.ngo_management import parse_number

# Tuple used for headers because CSV columns are fixed and must never change
ALLOCATION_HEADERS = (
    "allocation_id",
    "food_id",
    "ngo_id",
    "quantity_allocated",
    "priority_score",
    "allocation_time",
    "status",
)


def _clean_number(value):
    """Rounds floating-point drift and converts whole floats cleanly to int."""
    rounded = round(value, 6)
    if rounded == int(rounded):
        return int(rounded)
    return rounded


def load_allocation_data(file_path="data/allocations.csv"):
    """Loads all saved allocation records from CSV into a list of dictionaries."""
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        return []

    records = []
    seen_ids = set()

    with open(file_path, mode="r", newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)

        if not reader.fieldnames:
            return []

        for col in ALLOCATION_HEADERS:
            if col not in reader.fieldnames:
                raise ValueError(f"Missing required CSV column: {col}")

        row_number = 2
        for row in reader:
            is_blank = True
            for val in row.values():
                if val is not None and str(val).strip() != "":
                    is_blank = False
                    break

            if is_blank:
                row_number += 1
                continue

            try:
                alloc_id = "" if row.get("allocation_id") is None else row["allocation_id"].strip()
                food_id = "" if row.get("food_id") is None else row["food_id"].strip()
                ngo_id = "" if row.get("ngo_id") is None else row["ngo_id"].strip()
                alloc_time = "" if row.get("allocation_time") is None else row["allocation_time"].strip()
                status = "" if row.get("status") is None else row["status"].strip()

                if alloc_id == "" or food_id == "" or ngo_id == "" or status == "":
                    raise ValueError("Allocation text fields cannot be empty.")

                # Validate timestamp format
                parse_datetime_value(alloc_time, "allocation_time")

                qty = parse_number(row.get("quantity_allocated"), "quantity_allocated")
                if qty <= 0:
                    raise ValueError("quantity_allocated must be greater than 0.")

                score = round(parse_number(row.get("priority_score"), "priority_score"), 2)

                if alloc_id in seen_ids:
                    raise ValueError(f"Duplicate allocation_id '{alloc_id}' in CSV.")
                seen_ids.add(alloc_id)

                records.append(
                    {
                        "allocation_id": alloc_id,
                        "food_id": food_id,
                        "ngo_id": ngo_id,
                        "quantity_allocated": qty,
                        "priority_score": score,
                        "allocation_time": alloc_time,
                        "status": status,
                    }
                )
            except (KeyError, ValueError) as error:
                raise ValueError(f"Error on row {row_number} of {file_path}: {error}")

            row_number += 1

    return records


def generate_allocation_id(existing_ids):
    """Generates the next unique allocation ID (e.g., A001, A002) using O(1) set checks."""
    counter = len(existing_ids) + 1
    while True:
        candidate = f"A{counter:03d}"
        if candidate not in existing_ids:
            return candidate
        counter += 1


def save_allocation_results(
    allocations,
    file_path="data/allocations.csv",
    allocation_time=None,
):
    """
    Appends new allocation records to data/allocations.csv without deleting old records.
    Generates a unique allocation_id and timestamp for each new record and rejects duplicates.
    Returns the list of newly saved allocation records.
    """
    if type(allocations) is not list:
        raise ValueError("allocations must be a list of dictionaries.")

    if len(allocations) == 0:
        return []

    if allocation_time is None:
        default_time = datetime.now().strftime("%Y-%m-%d %H:%M")
    else:
        parsed_dt = parse_datetime_value(allocation_time, "allocation_time")
        default_time = parsed_dt.strftime("%Y-%m-%d %H:%M")

    # Load existing records so historical allocations are preserved
    existing_records = load_allocation_data(file_path)
    seen_ids = set()
    existing_signatures = set()

    for rec in existing_records:
        seen_ids.add(rec["allocation_id"])
        existing_signatures.add(
            (
                rec["food_id"],
                rec["ngo_id"],
                rec["quantity_allocated"],
                rec["priority_score"],
                rec["allocation_time"],
                rec["status"],
            )
        )

    new_records = []

    # Pass 1: Validate all incoming allocations BEFORE writing to disk
    for item in allocations:
        if type(item) is not dict:
            raise ValueError("Each allocation entry must be a dictionary.")

        required_fields = ("food_id", "ngo_id", "quantity_allocated", "priority_score", "status")
        for field in required_fields:
            if field not in item:
                raise ValueError(f"Missing required allocation field: {field}")

        food_id = str(item["food_id"]).strip()
        ngo_id = str(item["ngo_id"]).strip()
        status = str(item["status"]).strip()

        if food_id == "" or ngo_id == "" or status == "":
            raise ValueError("food_id, ngo_id, and status cannot be empty.")

        qty = parse_number(item["quantity_allocated"], "quantity_allocated")
        if qty <= 0:
            raise ValueError("quantity_allocated must be a positive number greater than 0.")

        score = round(parse_number(item["priority_score"], "priority_score"), 2)

        if "allocation_time" in item and item["allocation_time"] is not None:
            parsed_item_dt = parse_datetime_value(item["allocation_time"], "allocation_time")
            item_time = parsed_item_dt.strftime("%Y-%m-%d %H:%M")
        else:
            item_time = default_time

        if "allocation_id" in item and item["allocation_id"] is not None and str(item["allocation_id"]).strip() != "":
            alloc_id = str(item["allocation_id"]).strip()
            if alloc_id in seen_ids:
                raise ValueError(f"Duplicate allocation_id '{alloc_id}' cannot be saved.")
        else:
            alloc_id = generate_allocation_id(seen_ids)

        signature = (food_id, ngo_id, qty, score, item_time, status)
        if signature in existing_signatures:
            raise ValueError(
                f"Duplicate allocation record detected for {food_id} -> {ngo_id} at {item_time}."
            )

        seen_ids.add(alloc_id)
        existing_signatures.add(signature)

        new_records.append(
            {
                "allocation_id": alloc_id,
                "food_id": food_id,
                "ngo_id": ngo_id,
                "quantity_allocated": _clean_number(qty),
                "priority_score": score,
                "allocation_time": item_time,
                "status": status,
            }
        )

    # Pass 2: Write existing + new records cleanly to CSV
    parent_dir = os.path.dirname(file_path)
    if parent_dir != "":
        os.makedirs(parent_dir, exist_ok=True)

    all_records = existing_records + new_records

    with open(file_path, mode="w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=ALLOCATION_HEADERS)
        writer.writeheader()
        for rec in all_records:
            writer.writerow(rec)

    return new_records


def get_unallocated_reasons(food, ngos, eligible_ngos, remaining_food, current_datetime=None):
    """Identifies clear, factual reasons why food remained unallocated."""
    reasons = []

    if remaining_food <= 0:
        return reasons

    if not food["donation_approved"]:
        reasons.append("Food batch is not approved for donation.")
        return reasons

    if len(ngos) == 0:
        reasons.append("No NGOs are registered in the system.")
        return reasons

    if current_datetime is None:
        current_dt = datetime.now()
    else:
        current_dt = parse_datetime_value(current_datetime, "current_datetime")

    safe_until_dt = parse_datetime_value(food["safe_until"], "safe_until")
    food_category = str(food["category"]).strip().lower()

    category_mismatch_count = 0
    unavailable_count = 0
    zero_demand_or_cap_count = 0
    deadline_missed_count = 0

    for ngo in ngos:
        accepted_set = get_accepted_category_set(ngo["accepted_categories"])
        if food_category not in accepted_set:
            category_mismatch_count += 1
            continue

        if not ngo["available"]:
            unavailable_count += 1
            continue

        if ngo["remaining_demand"] <= 0 or ngo["remaining_capacity"] <= 0:
            zero_demand_or_cap_count += 1
            continue

        arrival = current_dt + timedelta(minutes=ngo["travel_minutes"])
        if arrival > safe_until_dt:
            deadline_missed_count += 1

    if len(eligible_ngos) == 0:
        reasons.append("No NGOs met all eligibility criteria for this batch.")
    else:
        reasons.append(
            "All eligible NGOs reached their remaining demand or capacity limits."
        )

    if category_mismatch_count > 0:
        reasons.append(
            f"{category_mismatch_count} NGO(s) do not accept the '{food['category']}' category."
        )
    if deadline_missed_count > 0:
        reasons.append(
            f"{deadline_missed_count} NGO(s) could not reach before the safe_until deadline ({food['safe_until']})."
        )
    if unavailable_count > 0:
        reasons.append(f"{unavailable_count} NGO(s) are currently unavailable.")
    if zero_demand_or_cap_count > 0:
        reasons.append(
            f"{zero_demand_or_cap_count} NGO(s) have zero remaining demand or capacity."
        )

    return reasons


def display_unallocated_food(food, remaining_food, reasons=None):
    """Displays details and reasons when surplus food remains unallocated."""
    print("\n--- Unallocated Food Summary ---")
    print(
        f"Food Batch: {food['food_id']} - {food['food_name']} "
        f"(Category: {food['category']}, Safe Until: {food['safe_until']})"
    )
    print(f"Remaining Unallocated Quantity: {remaining_food}")

    if reasons and len(reasons) > 0:
        print("Reasons:")
        for reason in reasons:
            print(f"  - {reason}")
    else:
        print("Reasons: No additional unallocated-food reasons recorded.")


def display_allocation_results(food, allocation_result, ngos=None, reasons=None):
    """Displays a formatted report of food batch details, NGO allocations, and remaining stock."""
    # Build O(1) lookup dictionary from ngo_id -> ngo_name if NGOs were supplied
    ngo_names = {}
    if ngos is not None:
        for ngo in ngos:
            ngo_names[ngo["ngo_id"]] = ngo["ngo_name"]

    allocations = allocation_result["allocations"]
    remaining_food = allocation_result["remaining_food"]

    print("\n============================================================")
    print("                 FOODBRIDGE ALLOCATION REPORT               ")
    print("============================================================")
    print(f"Food ID         : {food['food_id']}")
    print(f"Food Name       : {food['food_name']}")
    print(f"Category        : {food['category']}")
    print(f"Location        : {food['location']}")
    print(f"Safe Until      : {food['safe_until']}")
    print(f"Initial Qty     : {food['remaining_quantity']} (Total Batch: {food['total_quantity']})")
    print("------------------------------------------------------------")

    if len(allocations) == 0:
        print("No allocations were made for this food batch.")
    else:
        print(
            f"{'Alloc ID':<10} {'NGO ID':<8} {'NGO Name':<22} "
            f"{'Qty':<8} {'Priority':<10} {'Status':<10}"
        )
        print("-" * 72)
        total_allocated = 0
        for item in allocations:
            alloc_id = item.get("allocation_id", "-")
            ngo_id = item["ngo_id"]
            ngo_name = ngo_names.get(ngo_id, "N/A")
            qty = item["quantity_allocated"]
            score = item["priority_score"]
            status = item["status"]
            total_allocated += qty
            print(
                f"{alloc_id:<10} {ngo_id:<8} {ngo_name:<22} "
                f"{qty:<8} {score:<10.2f} {status:<10}"
            )
        print("-" * 72)
        print(f"Total Allocated : {_clean_number(total_allocated)}")

    print(f"Remaining Food  : {remaining_food}")
    print("============================================================")

    if remaining_food > 0:
        display_unallocated_food(food, remaining_food, reasons)


def display_allocation_history(allocations):
    """Displays all historical allocation records stored in data/allocations.csv."""
    print("\n============================================================")
    print("                 SAVED ALLOCATION HISTORY                   ")
    print("============================================================")
    if len(allocations) == 0:
        print("No allocation records found yet.")
        return

    print(
        f"{'Alloc ID':<10} {'Food ID':<9} {'NGO ID':<8} "
        f"{'Qty':<8} {'Priority':<10} {'Time':<18} {'Status':<10}"
    )
    print("-" * 78)
    for rec in allocations:
        print(
            f"{rec['allocation_id']:<10} {rec['food_id']:<9} {rec['ngo_id']:<8} "
            f"{rec['quantity_allocated']:<8} {rec['priority_score']:<10.2f} "
            f"{rec['allocation_time']:<18} {rec['status']:<10}"
        )