from modules.food_management import parse_quantity, validate_food
from modules.ngo_management import parse_number, validate_ngo
from modules.priority_calculator import calculate_priority, get_sort_key


def clean_number(value):
    """Rounds floating-point drift and converts whole floats cleanly to int."""
    rounded = round(value, 6)
    if rounded == int(rounded):
        return int(rounded)
    return rounded


def _parse_optional_transport_capacity(record, record_label):
    """
    Reads an optional 'transport_capacity' field only if present and not None.
    Does not invent or require the field if absent from the schema.
    """
    if "transport_capacity" not in record or record["transport_capacity"] is None:
        return None

    cap = parse_number(record["transport_capacity"], f"{record_label}.transport_capacity")
    if cap < 0:
        raise ValueError(f"{record_label}.transport_capacity cannot be negative.")
    return cap


def allocate_food(food, ranked_ngos):
    """
    Greedily allocates a single food batch to ranked NGOs in descending priority order.
    Returns a consistent summary dictionary without writing to CSV files or mutating inputs.
    """
    # Validate inputs using Member 1 and Member 2 validators
    validate_food(food)

    if type(ranked_ngos) is not list:
        raise ValueError("ranked_ngos must be a list of NGO dictionaries.")

    remaining_food = parse_quantity(food["remaining_quantity"], "remaining_quantity")
    food_id = str(food["food_id"]).strip()
    food_transport_cap = _parse_optional_transport_capacity(food, "food")

    # Copy and validate every NGO record so original inputs stay untouched
    working_ngos = []
    for ngo in ranked_ngos:
        validate_ngo(ngo)
        ngo_copy = ngo.copy()
        ngo_copy["ngo_id"] = str(ngo["ngo_id"]).strip()
        ngo_copy["remaining_demand"] = parse_number(
            ngo["remaining_demand"], "remaining_demand"
        )
        ngo_copy["remaining_capacity"] = parse_number(
            ngo["remaining_capacity"], "remaining_capacity"
        )

        # Use supplied priority_score if present; otherwise compute via Member 3's module
        if "priority_score" in ngo_copy and ngo_copy["priority_score"] is not None:
            ngo_copy["priority_score"] = round(
                parse_number(ngo_copy["priority_score"], "priority_score"), 2
            )
        else:
            ngo_copy["priority_score"] = calculate_priority(ngo_copy)

        # Validate optional NGO transport capacity only if present
        _parse_optional_transport_capacity(ngo_copy, f"ngo '{ngo_copy['ngo_id']}'")
        working_ngos.append(ngo_copy)

    # Guarantee descending priority order with ascending ngo_id tie-breaker
    ordered_ngos = sorted(working_ngos, key=get_sort_key)

    allocations = []

    # Edge cases: unapproved food, zero remaining food, or empty NGO list
    if not food["donation_approved"] or remaining_food <= 0 or len(ordered_ngos) == 0:
        return {
            "allocations": allocations,
            "remaining_food": clean_number(remaining_food),
            "updated_ngos": ordered_ngos,
        }

    # Greedy allocation loop: fulfill highest-priority NGOs first
    for ngo in ordered_ngos:
        if remaining_food <= 0:
            break  # Stop immediately once all food has been allocated

        if food_transport_cap is not None and food_transport_cap <= 0:
            break

        if not ngo["available"]:
            continue

        # Collect active limits: food left, NGO demand, NGO capacity, and optional transport cap
        limits = [
            remaining_food,
            ngo["remaining_demand"],
            ngo["remaining_capacity"],
        ]

        if food_transport_cap is not None:
            limits.append(food_transport_cap)

        ngo_transport_cap = _parse_optional_transport_capacity(
            ngo, f"ngo '{ngo['ngo_id']}'"
        )
        if ngo_transport_cap is not None:
            limits.append(ngo_transport_cap)

        allocated_qty = clean_number(min(limits))

        if allocated_qty <= 0:
            continue

        # Deduct allocated quantity safely from food and NGO copies
        remaining_food = clean_number(remaining_food - allocated_qty)
        ngo["remaining_demand"] = clean_number(ngo["remaining_demand"] - allocated_qty)
        ngo["remaining_capacity"] = clean_number(
            ngo["remaining_capacity"] - allocated_qty
        )

        if food_transport_cap is not None:
            food_transport_cap = clean_number(food_transport_cap - allocated_qty)

        allocations.append(
            {
                "food_id": food_id,
                "ngo_id": ngo["ngo_id"],
                "quantity_allocated": allocated_qty,
                "priority_score": ngo["priority_score"],
                "status": "allocated",
            }
        )

    return {
        "allocations": allocations,
        "remaining_food": remaining_food,
        "updated_ngos": ordered_ngos,
    }