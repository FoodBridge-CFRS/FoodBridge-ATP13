from datetime import datetime, timedelta

from modules.food_management import validate_food
from modules.ngo_management import parse_number, validate_ngo


def parse_datetime_value(value, field_name):
    """Converts a datetime object or 'YYYY-MM-DD HH:MM' string into a datetime object."""
    if isinstance(value, datetime):
        return value

    if type(value) is not str or value.strip() == "":
        raise ValueError(f"{field_name} must be a datetime or 'YYYY-MM-DD HH:MM' string.")

    cleaned = value.strip()
    try:
        parsed_dt = datetime.strptime(cleaned, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError(f"{field_name} '{cleaned}' must follow 'YYYY-MM-DD HH:MM' format.")

    if parsed_dt.strftime("%Y-%m-%d %H:%M") != cleaned:
        raise ValueError(f"{field_name} '{cleaned}' must follow 'YYYY-MM-DD HH:MM' format.")

    return parsed_dt


def get_accepted_category_set(accepted_categories_str):
    """Builds a lowercase set of accepted categories for O(1) membership checks."""
    categories = set()
    parts = accepted_categories_str.split(";")
    for part in parts:
        cleaned = part.strip().lower()
        if cleaned != "":
            categories.add(cleaned)
    return categories


def is_ngo_eligible(food, ngo, current_dt, safe_until_dt):
    """Checks all NGO-level eligibility conditions for a single approved food batch."""
    # Condition 1: NGO accepts the food category (case-insensitive O(1) set lookup)
    food_category = str(food["category"]).strip().lower()
    accepted_set = get_accepted_category_set(ngo["accepted_categories"])
    if food_category not in accepted_set:
        return False

    # Condition 2: Remaining demand must be greater than zero
    remaining_demand = parse_number(ngo["remaining_demand"], "remaining_demand")
    if remaining_demand <= 0:
        return False

    # Condition 3: Remaining capacity must be greater than zero
    remaining_capacity = parse_number(ngo["remaining_capacity"], "remaining_capacity")
    if remaining_capacity <= 0:
        return False

    # Condition 4: NGO must be available
    if not ngo["available"]:
        return False

    # Condition 6: Current time + travel time must not exceed safe_until deadline
    travel_minutes = parse_number(ngo["travel_minutes"], "travel_minutes")
    estimated_arrival = current_dt + timedelta(minutes=travel_minutes)
    if estimated_arrival > safe_until_dt:
        return False

    return True


def filter_eligible_ngos(food, ngos, current_datetime=None):
    """
    Filters and returns copies of NGOs eligible to receive the given food batch.
    Does not modify the original food dictionary, NGO list, or NGO dictionaries.
    """
    # Validate inputs using Member 1 and Member 2 validators
    validate_food(food)

    if type(ngos) is not list:
        raise ValueError("ngos must be a list of NGO dictionaries.")

    for ngo in ngos:
        validate_ngo(ngo)

    # Parse timestamps
    if current_datetime is None:
        current_dt = datetime.now()
    else:
        current_dt = parse_datetime_value(current_datetime, "current_datetime")

    safe_until_dt = parse_datetime_value(food["safe_until"], "safe_until")

    # Condition 5: Food batch must be donation-approved
    if not food["donation_approved"]:
        return []

    eligible_ngos = []

    for ngo in ngos:
        if is_ngo_eligible(food, ngo, current_dt, safe_until_dt):
            # Copy so caller's original NGO records are never mutated
            eligible_ngos.append(ngo.copy())

    return eligible_ngos