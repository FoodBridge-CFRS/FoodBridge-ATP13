import csv
import os

# Tuple used for headers because CSV columns are fixed and must never change
CSV_HEADERS = (
    "ngo_id",
    "ngo_name",
    "accepted_categories",
    "required_quantity",
    "remaining_demand",
    "capacity",
    "remaining_capacity",
    "urgency",
    "distance_km",
    "travel_minutes",
    "available",
)


def parse_bool(value):
    """Converts a CSV text value ('True'/'False') or bool into a strict Boolean."""
    if type(value) is bool:
        return value

    if type(value) is str:
        cleaned = value.strip().lower()
        if cleaned == "true":
            return True
        elif cleaned == "false":
            return False

    raise ValueError(f"Invalid boolean value for available: {value}")


def parse_number(value, field_name):
    """Converts a numeric input into an int (if whole) or float, rejecting invalid inputs."""
    # Reject booleans explicitly because bool behaves like int (True == 1, False == 0)
    if type(value) is bool or value is None:
        raise ValueError(f"{field_name} must be a valid number.")

    if type(value) is str and value.strip() == "":
        raise ValueError(f"{field_name} cannot be empty.")

    try:
        num = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid number.")

    # Reject special float values like nan or inf
    if num != num or num == float("inf") or num == float("-inf"):
        raise ValueError(f"{field_name} must be a finite number.")

    if num == int(num):
        return int(num)
    return num


def parse_categories(value):
    """Validates and normalizes semicolon-separated accepted food categories."""
    if type(value) is not str or value.strip() == "":
        raise ValueError("accepted_categories cannot be empty.")

    raw_parts = value.split(";")
    cleaned_categories = []
    seen_categories = set()  # O(1) lookup to catch duplicate categories in the same NGO

    for part in raw_parts:
        cat = part.strip()
        if cat == "":
            raise ValueError(
                "accepted_categories cannot contain empty values between semicolons."
            )

        # Ensure category contains valid readable characters and at least one letter
        has_letter = False
        for ch in cat:
            if ch.isalpha():
                has_letter = True
            elif ch not in (" ", "-", "_"):
                raise ValueError(
                    f"Invalid category '{cat}' in accepted_categories."
                )

        if not has_letter:
            raise ValueError(
                f"Invalid category '{cat}' in accepted_categories."
            )

        cat_lower = cat.lower()
        if cat_lower in seen_categories:
            raise ValueError(
                f"Duplicate category '{cat}' found in accepted_categories."
            )

        seen_categories.add(cat_lower)
        cleaned_categories.append(cat)

    return ";".join(cleaned_categories)


def validate_ngo(ngo):
    """Validates a single NGO dictionary against all FoodBridge rules."""
    # Check 1: Must be a dictionary with all 11 required keys
    if type(ngo) is not dict:
        raise ValueError("NGO record must be a dictionary.")

    for field in CSV_HEADERS:
        if field not in ngo:
            raise ValueError(f"Missing required field: {field}")

    # Check 2: Required text fields cannot be None or empty/spaces
    text_fields = ("ngo_id", "ngo_name")
    for field in text_fields:
        if ngo[field] is None or str(ngo[field]).strip() == "":
            raise ValueError(f"{field} cannot be empty.")

    # Check 3: Accepted categories must be valid, non-empty, semicolon-separated strings
    parse_categories(ngo["accepted_categories"])

    # Check 4: Required quantity must be a positive number (> 0)
    required_qty = parse_number(ngo["required_quantity"], "required_quantity")
    if required_qty <= 0:
        raise ValueError("required_quantity must be a positive number greater than 0.")

    # Check 5: Remaining demand must stay between 0 and required_quantity
    remaining_demand = parse_number(ngo["remaining_demand"], "remaining_demand")
    if remaining_demand < 0 or remaining_demand > required_qty:
        raise ValueError(
            f"remaining_demand ({remaining_demand}) must be between 0 and {required_qty}."
        )

    # Check 6: Capacity must be a positive number (> 0)
    capacity = parse_number(ngo["capacity"], "capacity")
    if capacity <= 0:
        raise ValueError("capacity must be a positive number greater than 0.")

    # Check 7: Remaining capacity must stay between 0 and capacity
    remaining_capacity = parse_number(ngo["remaining_capacity"], "remaining_capacity")
    if remaining_capacity < 0 or remaining_capacity > capacity:
        raise ValueError(
            f"remaining_capacity ({remaining_capacity}) must be between 0 and {capacity}."
        )

    # Check 8: Urgency must be between 0 and 100 inclusive
    urgency = parse_number(ngo["urgency"], "urgency")
    if urgency < 0 or urgency > 100:
        raise ValueError(f"urgency ({urgency}) must be between 0 and 100.")

    # Check 9: Distance and travel time cannot be negative
    distance_km = parse_number(ngo["distance_km"], "distance_km")
    if distance_km < 0:
        raise ValueError("distance_km cannot be negative.")

    travel_minutes = parse_number(ngo["travel_minutes"], "travel_minutes")
    if travel_minutes < 0:
        raise ValueError("travel_minutes cannot be negative.")

    # Check 10: Availability must be a strict Boolean (True or False)
    if type(ngo["available"]) is not bool:
        raise ValueError("available must be a Boolean (True or False).")

    return True


def _build_clean_ngo(ngo):
    """Builds a clean, normalized NGO dictionary with properly converted Python types."""
    return {
        "ngo_id": str(ngo["ngo_id"]).strip(),
        "ngo_name": str(ngo["ngo_name"]).strip(),
        "accepted_categories": parse_categories(ngo["accepted_categories"]),
        "required_quantity": parse_number(ngo["required_quantity"], "required_quantity"),
        "remaining_demand": parse_number(ngo["remaining_demand"], "remaining_demand"),
        "capacity": parse_number(ngo["capacity"], "capacity"),
        "remaining_capacity": parse_number(ngo["remaining_capacity"], "remaining_capacity"),
        "urgency": parse_number(ngo["urgency"], "urgency"),
        "distance_km": parse_number(ngo["distance_km"], "distance_km"),
        "travel_minutes": parse_number(ngo["travel_minutes"], "travel_minutes"),
        "available": ngo["available"],
    }


def load_ngo_data(file_path="data/ngos.csv"):
    """Loads all NGO records from CSV into a list of dictionaries."""
    # Edge case: missing or completely empty file
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        return []

    ngos = []
    seen_ids = set()  # O(1) lookup to detect duplicate NGO IDs while loading

    with open(file_path, mode="r", newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)

        # Edge case: file has no header row
        if not reader.fieldnames:
            return []

        # Verify all required CSV columns exist in the header
        for col in CSV_HEADERS:
            if col not in reader.fieldnames:
                raise ValueError(f"Missing required CSV column: {col}")

        row_number = 2  # Row 1 is the header row
        for row in reader:
            # Flag variable to skip completely blank lines
            is_blank = True
            for val in row.values():
                if val is not None and str(val).strip() != "":
                    is_blank = False
                    break

            if is_blank:
                row_number += 1
                continue

            try:
                ngo_id = "" if row.get("ngo_id") is None else row["ngo_id"].strip()
                ngo_name = "" if row.get("ngo_name") is None else row["ngo_name"].strip()
                raw_cats = "" if row.get("accepted_categories") is None else row["accepted_categories"].strip()

                record = {
                    "ngo_id": ngo_id,
                    "ngo_name": ngo_name,
                    "accepted_categories": parse_categories(raw_cats),
                    "required_quantity": parse_number(row.get("required_quantity"), "required_quantity"),
                    "remaining_demand": parse_number(row.get("remaining_demand"), "remaining_demand"),
                    "capacity": parse_number(row.get("capacity"), "capacity"),
                    "remaining_capacity": parse_number(row.get("remaining_capacity"), "remaining_capacity"),
                    "urgency": parse_number(row.get("urgency"), "urgency"),
                    "distance_km": parse_number(row.get("distance_km"), "distance_km"),
                    "travel_minutes": parse_number(row.get("travel_minutes"), "travel_minutes"),
                    "available": parse_bool(row.get("available")),
                }

                validate_ngo(record)

                if record["ngo_id"] in seen_ids:
                    raise ValueError(f"Duplicate ngo_id '{record['ngo_id']}' in CSV.")
                seen_ids.add(record["ngo_id"])

                ngos.append(record)
            except (KeyError, ValueError) as error:
                raise ValueError(f"Error on row {row_number} of {file_path}: {error}")

            row_number += 1

    return ngos


def save_ngo_data(ngos, file_path="data/ngos.csv"):
    """Validates all NGO records, checks for duplicate IDs using a set, and writes to CSV."""
    if type(ngos) is not list:
        raise ValueError("NGO data to save must be a list of dictionaries.")

    seen_ids = set()  # O(1) lookup per ID -> O(n) total duplicate check
    cleaned_records = []

    # Pass 1: Validate every record BEFORE opening or overwriting the file
    for ngo in ngos:
        validate_ngo(ngo)
        clean_ngo = _build_clean_ngo(ngo)
        nid = clean_ngo["ngo_id"]
        if nid in seen_ids:
            raise ValueError(f"Duplicate ngo_id found while saving: '{nid}'")
        seen_ids.add(nid)
        cleaned_records.append(clean_ngo)

    # Ensure the folder (e.g., 'data') exists before creating the CSV
    parent_dir = os.path.dirname(file_path)
    if parent_dir != "":
        os.makedirs(parent_dir, exist_ok=True)

    # Pass 2: All records are verified, so write safely to disk
    with open(file_path, mode="w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
        writer.writeheader()
        for record in cleaned_records:
            writer.writerow(record)


def register_ngo(ngo, file_path="data/ngos.csv"):
    """Validates a new NGO, rejects duplicate IDs using a set, and saves all records."""
    # Step 1: Validate the incoming NGO before touching the CSV
    validate_ngo(ngo)

    # Step 2: Load existing records so we never lose previously registered NGOs
    existing_ngos = load_ngo_data(file_path)
    new_record = _build_clean_ngo(ngo)
    new_id = new_record["ngo_id"]

    # Step 3: Build a set of existing IDs for O(1) membership check
    existing_ids = set()
    for item in existing_ngos:
        existing_ids.add(item["ngo_id"])

    if new_id in existing_ids:
        raise ValueError(f"NGO ID '{new_id}' already exists. NGO ID must be unique.")

    # Step 4: Append clean copy and save everything back
    existing_ngos.append(new_record)
    save_ngo_data(existing_ngos, file_path)
    return new_record

def update_ngo_after_allocation(ngo_id, quantity_allocated, file_path="data/ngos.csv"):
    """Finds an NGO by ID, deducts allocated quantity from demand and capacity, and saves updates."""
    if ngo_id is None or str(ngo_id).strip() == "":
        raise ValueError("ngo_id cannot be empty.")

    qty_alloc = parse_number(quantity_allocated, "quantity_allocated")
    if qty_alloc <= 0:
        raise ValueError("quantity_allocated must be a positive number greater than 0.")

    ngos = load_ngo_data(file_path)
    target_id = str(ngo_id).strip()

    # Build a dictionary keyed by ngo_id for O(1) lookup
    ngos_by_id = {}
    for ngo in ngos:
        ngos_by_id[ngo["ngo_id"]] = ngo

    if target_id not in ngos_by_id:
        raise ValueError(f"NGO ID '{target_id}' not found.")

    target_ngo = ngos_by_id[target_id]

    # Guard check 1: Allocation cannot exceed remaining demand
    if qty_alloc > target_ngo["remaining_demand"]:
        raise ValueError(
            f"Cannot allocate {qty_alloc} to '{target_id}'. "
            f"Only {target_ngo['remaining_demand']} remaining demand."
        )

    # Guard check 2: Allocation cannot exceed remaining capacity
    if qty_alloc > target_ngo["remaining_capacity"]:
        raise ValueError(
            f"Cannot allocate {qty_alloc} to '{target_id}'. "
            f"Only {target_ngo['remaining_capacity']} remaining capacity."
        )

    new_demand = round(target_ngo["remaining_demand"] - qty_alloc, 6)
    if new_demand == int(new_demand):
        new_demand = int(new_demand)

    new_capacity = round(target_ngo["remaining_capacity"] - qty_alloc, 6)
    if new_capacity == int(new_capacity):
        new_capacity = int(new_capacity)

    target_ngo["remaining_demand"] = new_demand
    target_ngo["remaining_capacity"] = new_capacity

    save_ngo_data(ngos, file_path)
    return target_ngo