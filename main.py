import os
from datetime import datetime

from modules.allocation_engine import allocate_food
from modules.eligibility import filter_eligible_ngos, parse_datetime_value
from modules.food_management import (
    load_food_data,
    parse_bool,
    parse_quantity,
    register_food,
    save_food_data,
    update_food_quantity,
)
from modules.ngo_management import (
    load_ngo_data,
    parse_number,
    register_ngo,
    save_ngo_data,
    update_ngo_after_allocation,
)
from modules.priority_calculator import rank_ngos
from modules.report import (
    display_allocation_history,
    display_allocation_results,
    get_unallocated_reasons,
    load_allocation_data,
    save_allocation_results,
)

FOOD_FILE = "data/food_batches.csv"
NGO_FILE = "data/ngos.csv"
ALLOCATION_FILE = "data/allocations.csv"


def display_menu():
    """Displays the main FoodBridge command-line menu."""
    print("\n==============================================")
    print("  FoodBridge - Campus Food Redistribution CLI ")
    print("==============================================")
    print("1. View available food batches")
    print("2. Register a food donation")
    print("3. Register an NGO")
    print("4. View NGO records")
    print("5. Run food allocation")
    print("6. View allocation results")
    print("7. Exit")
    print("==============================================")


def view_food_batches(food_file=FOOD_FILE):
    """Loads and displays all food batches from CSV."""
    foods = load_food_data(food_file)
    print("\n--- Food Batches ---")
    if len(foods) == 0:
        print("No food batches registered yet.")
        return foods

    print(
        f"{'ID':<7} {'Name':<18} {'Category':<13} {'Rem/Total':<11} "
        f"{'Safe Until':<18} {'Location':<16} {'Approved':<8}"
    )
    print("-" * 96)
    for food in foods:
        qty_str = f"{food['remaining_quantity']}/{food['total_quantity']}"
        print(
            f"{food['food_id']:<7} {food['food_name']:<18} {food['category']:<13} "
            f"{qty_str:<11} {food['safe_until']:<18} {food['location']:<16} "
            f"{str(food['donation_approved']):<8}"
        )
    return foods


def view_ngo_records(ngo_file=NGO_FILE):
    """Loads and displays all NGO records from CSV."""
    ngos = load_ngo_data(ngo_file)
    print("\n--- Registered NGOs ---")
    if len(ngos) == 0:
        print("No NGOs registered yet.")
        return ngos

    print(
        f"{'ID':<6} {'Name':<22} {'Categories':<20} {'Demand':<10} "
        f"{'Capacity':<10} {'Urg':<5} {'Dist':<6} {'Min':<5} {'Avail':<6}"
    )
    print("-" * 98)
    for ngo in ngos:
        dem_str = f"{ngo['remaining_demand']}/{ngo['required_quantity']}"
        cap_str = f"{ngo['remaining_capacity']}/{ngo['capacity']}"
        print(
            f"{ngo['ngo_id']:<6} {ngo['ngo_name']:<22} {ngo['accepted_categories']:<20} "
            f"{dem_str:<10} {cap_str:<10} {ngo['urgency']:<5} "
            f"{ngo['distance_km']:<6} {ngo['travel_minutes']:<5} {str(ngo['available']):<6}"
        )
    return ngos


def select_food_batch(foods):
    """Displays food batches and lets the user choose one by food_id or row number."""
    if len(foods) == 0:
        print("No food batches available to select.")
        return None

    print("\n--- Select a Food Batch for Allocation ---")
    for index, food in enumerate(foods, start=1):
        print(
            f"{index}. {food['food_id']} | {food['food_name']} ({food['category']}) | "
            f"Remaining: {food['remaining_quantity']}/{food['total_quantity']} | "
            f"Safe Until: {food['safe_until']} | Approved: {food['donation_approved']}"
        )

    choice = input("Enter Food ID or list number (or 'q' to cancel): ").strip()
    if choice.lower() == "q" or choice == "":
        return None

    # Check if user entered a list number
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(foods):
            return foods[idx]

    # Otherwise perform linear search by food_id (case-insensitive)
    for food in foods:
        if food["food_id"].lower() == choice.lower():
            return food

    print(f"Food batch '{choice}' not found.")
    return None


def _prompt_register_food(food_file=FOOD_FILE):
    """Collects user input for a new food batch and registers it via Member 1's module."""
    print("\n--- Register New Food Donation ---")
    try:
        food_id = input("Food ID (e.g., F004): ").strip()
        food_name = input("Food Name (e.g., Veg Meals): ").strip()
        category = input("Category (e.g., vegetarian, vegan, cooked): ").strip()
        total_qty = parse_quantity(input("Total Quantity: ").strip(), "total_quantity")
        safe_until = input("Safe Until (YYYY-MM-DD HH:MM): ").strip()
        location = input("Location (e.g., Cafeteria A): ").strip()
        approved = parse_bool(input("Donation Approved? (True/False): ").strip())

        food_record = {
            "food_id": food_id,
            "food_name": food_name,
            "category": category,
            "total_quantity": total_qty,
            "remaining_quantity": total_qty,
            "safe_until": safe_until,
            "location": location,
            "donation_approved": approved,
        }

        saved = register_food(food_record, food_file)
        print(f"Successfully registered food batch '{saved['food_id']}'.")
    except ValueError as error:
        print(f"Registration failed: {error}")


def _prompt_register_ngo(ngo_file=NGO_FILE):
    """Collects user input for a new NGO and registers it via Member 2's module."""
    print("\n--- Register New NGO ---")
    try:
        ngo_id = input("NGO ID (e.g., N004): ").strip()
        ngo_name = input("NGO Name: ").strip()
        categories = input("Accepted Categories (semicolon-separated, e.g., vegetarian;vegan): ").strip()
        req_qty = parse_number(input("Required Quantity: ").strip(), "required_quantity")
        capacity = parse_number(input("Storage/Distribution Capacity: ").strip(), "capacity")
        urgency = parse_number(input("Urgency Score (0-100): ").strip(), "urgency")
        distance_km = parse_number(input("Distance in km: ").strip(), "distance_km")
        travel_minutes = parse_number(input("Travel Time in minutes: ").strip(), "travel_minutes")
        available = parse_bool(input("Available now? (True/False): ").strip())

        ngo_record = {
            "ngo_id": ngo_id,
            "ngo_name": ngo_name,
            "accepted_categories": categories,
            "required_quantity": req_qty,
            "remaining_demand": req_qty,
            "capacity": capacity,
            "remaining_capacity": capacity,
            "urgency": urgency,
            "distance_km": distance_km,
            "travel_minutes": travel_minutes,
            "available": available,
        }

        saved = register_ngo(ngo_record, ngo_file)
        print(f"Successfully registered NGO '{saved['ngo_id']}'.")
    except ValueError as error:
        print(f"Registration failed: {error}")


def _restore_snapshot(
    original_foods,
    original_ngos,
    original_allocations,
    alloc_existed,
    food_file,
    ngo_file,
    allocation_file,
):
    """Restores CSV files to their pre-allocation state if any save step fails midway."""
    save_food_data(original_foods, food_file)
    save_ngo_data(original_ngos, ngo_file)

    if alloc_existed:
        # Rewrite original allocations cleanly
        if os.path.exists(allocation_file):
            os.remove(allocation_file)
        if len(original_allocations) > 0:
            save_allocation_results(original_allocations, allocation_file)
    else:
        if os.path.exists(allocation_file) and os.path.isfile(allocation_file):
            os.remove(allocation_file)


def run_allocation(
    food_id=None,
    food_file=FOOD_FILE,
    ngo_file=NGO_FILE,
    allocation_file=ALLOCATION_FILE,
    current_datetime=None,
    interactive=True,
):
    """
    Executes the full 10-step FoodBridge allocation pipeline:
    1. Load food records
    2. Select food batch
    3. Load NGO records
    4. Filter eligible NGOs
    5. Rank NGOs by priority score
    6. Run greedy allocation
    7-9. Update and save food, NGO, and allocation CSV files with rollback protection
    10. Display allocation report (and unallocated food reasons if any)
    """
    # Step 1: Load food records
    foods = load_food_data(food_file)
    if len(foods) == 0:
        if interactive:
            print("No food batches available in the system.")
        return None

    # Step 2: Select food batch
    selected_food = None
    if food_id is None:
        selected_food = select_food_batch(foods)
        if selected_food is None:
            return None
    else:
        target_id = str(food_id).strip()
        for food in foods:
            if food["food_id"] == target_id:
                selected_food = food
                break
        if selected_food is None:
            raise ValueError(f"Food ID '{target_id}' not found.")

    # Resolve timestamp for eligibility check and allocation log
    if current_datetime is None:
        if interactive:
            time_input = input(
                "Enter current date/time (YYYY-MM-DD HH:MM) or press Enter for current time: "
            ).strip()
            if time_input == "":
                current_dt = datetime.now()
            else:
                current_dt = parse_datetime_value(time_input, "current_datetime")
        else:
            current_dt = datetime.now()
    else:
        current_dt = parse_datetime_value(current_datetime, "current_datetime")

    current_dt_str = current_dt.strftime("%Y-%m-%d %H:%M")

    # Guard: Do not allocate food that has already been completely distributed
    if selected_food["remaining_quantity"] <= 0:
        empty_result = {
            "allocations": [],
            "remaining_food": 0,
            "updated_ngos": [],
        }
        if interactive:
            print(
                f"\nFood batch '{selected_food['food_id']}' has already been fully distributed "
                f"(remaining_quantity = 0)."
            )
            display_allocation_results(selected_food, empty_result)
        return empty_result

    # Step 3: Load NGO records
    ngos = load_ngo_data(ngo_file)

    # Step 4: Filter eligible NGOs
    eligible_ngos = filter_eligible_ngos(selected_food, ngos, current_datetime=current_dt)

    # Step 5: Calculate and rank priority scores
    ranked_ngos = rank_ngos(eligible_ngos)

    # Step 6: Run greedy allocation
    allocation_result = allocate_food(selected_food, ranked_ngos)
    new_allocations = allocation_result["allocations"]

    # Compute reasons if any food remains unallocated
    reasons = get_unallocated_reasons(
        selected_food,
        ngos,
        eligible_ngos,
        allocation_result["remaining_food"],
        current_datetime=current_dt,
    )

    saved_allocations = []

    # Steps 7-9: Persist updates atomically with rollback protection
    if len(new_allocations) > 0:
        # Capture pre-update snapshots in case any file write fails midway
        original_foods = [f.copy() for f in foods]
        original_ngos = [n.copy() for n in ngos]
        alloc_existed = os.path.exists(allocation_file) and os.path.isfile(allocation_file)
        original_allocations = load_allocation_data(allocation_file) if alloc_existed else []

        try:
            for item in new_allocations:
                update_food_quantity(
                    item["food_id"], item["quantity_allocated"], food_file
                )
                update_ngo_after_allocation(
                    item["ngo_id"], item["quantity_allocated"], ngo_file
                )

            saved_allocations = save_allocation_results(
                new_allocations,
                file_path=allocation_file,
                allocation_time=current_dt_str,
            )
        except Exception as error:
            _restore_snapshot(
                original_foods,
                original_ngos,
                original_allocations,
                alloc_existed,
                food_file,
                ngo_file,
                allocation_file,
            )
            raise RuntimeError(
                f"Allocation failed and all CSV changes were rolled back: {error}"
            )

        allocation_result["allocations"] = saved_allocations

    # Step 10: Display results
    if interactive:
        display_allocation_results(
            selected_food,
            allocation_result,
            ngos=ngos,
            reasons=reasons,
        )

    return allocation_result


def main():
    """Main interactive CLI loop for FoodBridge."""
    while True:
        display_menu()
        choice = input("Choose an option (1-7): ").strip()

        if choice == "1":
            try:
                view_food_batches(FOOD_FILE)
            except ValueError as error:
                print(f"Error loading food batches: {error}")

        elif choice == "2":
            _prompt_register_food(FOOD_FILE)

        elif choice == "3":
            _prompt_register_ngo(NGO_FILE)

        elif choice == "4":
            try:
                view_ngo_records(NGO_FILE)
            except ValueError as error:
                print(f"Error loading NGO records: {error}")

        elif choice == "5":
            try:
                run_allocation(
                    food_file=FOOD_FILE,
                    ngo_file=NGO_FILE,
                    allocation_file=ALLOCATION_FILE,
                    interactive=True,
                )
            except (ValueError, RuntimeError) as error:
                print(f"Allocation error: {error}")

        elif choice == "6":
            try:
                history = load_allocation_data(ALLOCATION_FILE)
                display_allocation_history(history)
            except ValueError as error:
                print(f"Error loading allocation history: {error}")

        elif choice == "7":
            print("Exiting FoodBridge. Thank you for reducing food waste!")
            break

        else:
            print("Invalid option. Please enter a number from 1 to 7.")


if __name__ == "__main__":
    main()