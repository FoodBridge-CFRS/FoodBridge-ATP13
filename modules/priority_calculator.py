"""
Priority Calculation Module for FoodBridge.

Assumed project priority formula:
    P = 0.40 * U + 0.35 * D + 0.25 * S
Where:
    U = urgency score (0 to 100)
    D = unmet demand score = (remaining_demand / required_quantity) * 100
    S = distance suitability score = max(0, 100 - 10 * distance_km)

Note: The weights (0.40, 0.35, 0.25) and the 10-point-per-km distance penalty
are agreed project assumptions for FoodBridge, not established industry standards.
"""

# Fixed project weights stored as module-level constants
URGENCY_WEIGHT = 0.40
DEMAND_WEIGHT = 0.35
DISTANCE_WEIGHT = 0.25
DISTANCE_PENALTY_PER_KM = 10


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


def _check_ngo_dict(ngo):
    """Ensures the supplied NGO record is a dictionary."""
    if type(ngo) is not dict:
        raise ValueError("NGO record must be a dictionary.")


def calculate_demand_score(ngo):
    """
    Calculates unmet demand score on a 0-100 scale:
        demand_score = (remaining_demand / required_quantity) * 100
    """
    _check_ngo_dict(ngo)

    if "required_quantity" not in ngo:
        raise ValueError("Missing required field: required_quantity")
    if "remaining_demand" not in ngo:
        raise ValueError("Missing required field: remaining_demand")

    required_qty = parse_number(ngo["required_quantity"], "required_quantity")
    if required_qty <= 0:
        raise ValueError(
            "required_quantity must be a positive number greater than 0."
        )

    remaining_demand = parse_number(ngo["remaining_demand"], "remaining_demand")
    if remaining_demand < 0 or remaining_demand > required_qty:
        raise ValueError(
            f"remaining_demand ({remaining_demand}) must be between 0 and {required_qty}."
        )

    return (remaining_demand / required_qty) * 100


def calculate_distance_score(ngo):
    """
    Calculates distance suitability score on a 0-100 scale:
        distance_score = max(0, 100 - 10 * distance_km)
    """
    _check_ngo_dict(ngo)

    if "distance_km" not in ngo:
        raise ValueError("Missing required field: distance_km")

    distance_km = parse_number(ngo["distance_km"], "distance_km")
    if distance_km < 0:
        raise ValueError("distance_km cannot be negative.")

    return max(0, 100 - DISTANCE_PENALTY_PER_KM * distance_km)

def calculate_priority(ngo):
    """
    Calculates the weighted final priority score for a single NGO,
    rounded to two decimal places.
    """
    _check_ngo_dict(ngo)

    if "urgency" not in ngo:
        raise ValueError("Missing required field: urgency")

    urgency_score = parse_number(ngo["urgency"], "urgency")
    if urgency_score < 0 or urgency_score > 100:
        raise ValueError(f"urgency ({urgency_score}) must be between 0 and 100.")

    demand_score = calculate_demand_score(ngo)
    distance_score = calculate_distance_score(ngo)

    priority_score = (
        URGENCY_WEIGHT * urgency_score
        + DEMAND_WEIGHT * demand_score
        + DISTANCE_WEIGHT * distance_score
    )

    return round(priority_score, 2)


def get_sort_key(ngo_record):
    """
    Returns a tuple sort key for ranking NGOs:
    - Negative priority_score sorts highest priority first (descending)
    - Positive ngo_id breaks ties alphabetically/ascending
    """
    return (-ngo_record["priority_score"], ngo_record["ngo_id"])


def rank_ngos(ngos):
    """
    Calculates priority scores for all NGOs and returns a new list sorted by:
    1. Descending priority_score
    2. Ascending ngo_id (tie-breaker)

    Does not modify the original list or any input NGO dictionary.
    """
    if type(ngos) is not list:
        raise ValueError("ngos must be a list of NGO dictionaries.")

    if len(ngos) == 0:
        return []

    scored_ngos = []

    for ngo in ngos:
        _check_ngo_dict(ngo)

        if "ngo_id" not in ngo or ngo["ngo_id"] is None or str(ngo["ngo_id"]).strip() == "":
            raise ValueError("ngo_id cannot be empty.")

        score = calculate_priority(ngo)

        # Copy the dictionary so we never mutate the caller's original NGO record
        ngo_copy = ngo.copy()
        ngo_copy["ngo_id"] = str(ngo["ngo_id"]).strip()
        ngo_copy["priority_score"] = score
        scored_ngos.append(ngo_copy)

    return sorted(scored_ngos, key=get_sort_key)