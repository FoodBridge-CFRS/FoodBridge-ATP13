import csv
import os
from datetime import datetime

# Tuple used for headers because CSV columns are fixed and must never change
CSV_HEADERS = (
    "food_id",
    "food_name",
    "category",
    "total_quantity",
    "remaining_quantity",
    "safe_until",
    "location",
    "donation_approved",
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

    raise ValueError(f"Invalid boolean value for donation_approved: {value}")


def parse_quantity(value, field_name):
    """Converts a quantity into an int (if whole) or float, rejecting invalid inputs."""
    if type(value) is bool or value is None:
        raise ValueError(f"{field_name} must be a valid number.")

    if type(value) is str and value.strip() == "":
        raise ValueError(f"{field_name} cannot be empty.")

    try:
        num = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid number.")

    if num == int(num):
        return int(num)
    return num


def validate_food(food):
    """Validates a single food batch dictionary against all FoodBridge rules."""
    # Check 1: Must be a dictionary with all 8 required keys
    if type(food) is not dict:
        raise ValueError("Food record must be a dictionary.")

    for field in CSV_HEADERS:
        if field not in food:
            raise ValueError(f"Missing required field: {field}")

    # Check 2: Required text fields cannot be None or empty/spaces
    text_fields = ("food_id", "food_name", "category", "location")
    for field in text_fields:
        if food[field] is None or str(food[field]).strip() == "":
            raise ValueError(f"{field} cannot be empty.")

    # Check 3: Total quantity must be a positive number (> 0)
    total_qty = parse_quantity(food["total_quantity"], "total_quantity")
    if total_qty <= 0:
        raise ValueError("total_quantity must be a positive number greater than 0.")

    # Check 4: Remaining quantity must stay between 0 and total_quantity
    remaining_qty = parse_quantity(food["remaining_quantity"], "remaining_quantity")
    if remaining_qty < 0 or remaining_qty > total_qty:
        raise ValueError(
            f"remaining_quantity ({remaining_qty}) must be between 0 and {total_qty}."
        )

    # Check 5: Safe-until timestamp must strictly match YYYY-MM-DD HH:MM
    if food["safe_until"] is None:
        raise ValueError("safe_until cannot be empty.")

    safe_until_str = str(food["safe_until"]).strip()
    try:
        parsed_dt = datetime.strptime(safe_until_str, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(
            f"safe_until '{safe_until_str}' must follow 'YYYY-MM-DD HH:MM' format."
        )

    if parsed_dt.strftime("%Y-%m-%d %H:%M") != safe_until_str:
        raise ValueError(
            f"safe_until '{safe_until_str}' must follow 'YYYY-MM-DD HH:MM' format."
        )

    # Check 6: Donation approval must be a strict Boolean (True or False)
    if type(food["donation_approved"]) is not bool:
        raise ValueError("donation_approved must be a Boolean (True or False).")

    return True


def load_food_data(file_path="data/food_batches.csv"):
    """Loads all food batch records from CSV into a list of dictionaries."""
    # Edge case: missing or completely empty file
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        return []

    foods = []
    seen_ids = set()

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
                food_id = "" if row.get("food_id") is None else row["food_id"].strip()
                food_name = "" if row.get("food_name") is None else row["food_name"].strip()
                category = "" if row.get("category") is None else row["category"].strip()
                safe_until = "" if row.get("safe_until") is None else row["safe_until"].strip()
                location = "" if row.get("location") is None else row["location"].strip()

                record = {
                    "food_id": food_id,
                    "food_name": food_name,
                    "category": category,
                    "total_quantity": parse_quantity(row.get("total_quantity"), "total_quantity"),
                    "remaining_quantity": parse_quantity(
                        row.get("remaining_quantity"), "remaining_quantity"
                    ),
                    "safe_until": safe_until,
                    "location": location,
                    "donation_approved": parse_bool(row.get("donation_approved")),
                }

                validate_food(record)

                if record["food_id"] in seen_ids:
                    raise ValueError(f"Duplicate food_id '{record['food_id']}' in CSV.")
                seen_ids.add(record["food_id"])

                foods.append(record)
            except (KeyError, ValueError) as error:
                raise ValueError(f"Error on row {row_number} of {file_path}: {error}")

            row_number += 1

    return foods


def save_food_data(foods, file_path="data/food_batches.csv"):
    """Validates all records, checks for duplicate IDs using a set, and writes to CSV."""
    seen_ids = set()  # O(1) lookup per ID -> O(n) total duplicate check

    # Pass 1: Validate every record BEFORE opening or overwriting the file
    for food in foods:
        validate_food(food)
        fid = str(food["food_id"]).strip()
        if fid in seen_ids:
            raise ValueError(f"Duplicate food_id found while saving: '{fid}'")
        seen_ids.add(fid)

    # Ensure the folder (e.g., 'data') exists before creating the CSV
    parent_dir = os.path.dirname(file_path)
    if parent_dir != "":
        os.makedirs(parent_dir, exist_ok=True)

    # Pass 2: All records are verified, so write safely to disk
    with open(file_path, mode="w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
        writer.writeheader()
        for food in foods:
            writer.writerow(
                {
                    "food_id": str(food["food_id"]).strip(),
                    "food_name": str(food["food_name"]).strip(),
                    "category": str(food["category"]).strip(),
                    "total_quantity": parse_quantity(food["total_quantity"], "total_quantity"),
                    "remaining_quantity": parse_quantity(
                        food["remaining_quantity"], "remaining_quantity"
                    ),
                    "safe_until": str(food["safe_until"]).strip(),
                    "location": str(food["location"]).strip(),
                    "donation_approved": food["donation_approved"],
                }
            )
def register_food(food, file_path="data/food_batches.csv"):
    """Validates a new food donation, rejects duplicate IDs, and saves all records."""
    # Step 1: Validate the incoming donation before touching the CSV
    validate_food(food)

    # Step 2: Load existing records so we never lose previous donations
    existing_foods = load_food_data(file_path)
    new_id = str(food["food_id"]).strip()

    # Step 3: Linear search to verify food_id is unique
    for item in existing_foods:
        if item["food_id"] == new_id:
            raise ValueError(f"Food ID '{new_id}' already exists. Food ID must be unique.")

    # Step 4: Create a clean record, append to list, and save everything back
    new_record = {
        "food_id": new_id,
        "food_name": str(food["food_name"]).strip(),
        "category": str(food["category"]).strip(),
        "total_quantity": parse_quantity(food["total_quantity"], "total_quantity"),
        "remaining_quantity": parse_quantity(
            food["remaining_quantity"], "remaining_quantity"
        ),
        "safe_until": str(food["safe_until"]).strip(),
        "location": str(food["location"]).strip(),
        "donation_approved": food["donation_approved"],
    }

    existing_foods.append(new_record)
    save_food_data(existing_foods, file_path)
    return new_record


def update_food_quantity(food_id, quantity_to_subtract, file_path="data/food_batches.csv"):
    """Finds a food batch by ID, deducts allocated stock safely, and saves updates."""
    if food_id is None or str(food_id).strip() == "":
        raise ValueError("food_id cannot be empty.")

    qty_sub = parse_quantity(quantity_to_subtract, "quantity_to_subtract")
    if qty_sub <= 0:
        raise ValueError("quantity_to_subtract must be a positive number greater than 0.")

    foods = load_food_data(file_path)
    target_id = str(food_id).strip()
    updated_food = None

    # Linear search through the list to locate the matching food batch
    for food in foods:
        if food["food_id"] == target_id:
            new_remaining = round(food["remaining_quantity"] - qty_sub, 6)

            # Guard check: remaining quantity can never go negative
            if new_remaining < 0:
                raise ValueError(
                    f"Cannot subtract {qty_sub} from '{target_id}'. "
                    f"Only {food['remaining_quantity']} remaining."
                )

            if new_remaining == int(new_remaining):
                new_remaining = int(new_remaining)

            food["remaining_quantity"] = new_remaining
            updated_food = food
            break  # Stop searching as soon as we find and update the matching ID

    if updated_food is None:
        raise ValueError(f"Food ID '{target_id}' not found.")

    save_food_data(foods, file_path)
    return updated_food