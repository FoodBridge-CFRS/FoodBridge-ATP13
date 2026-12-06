# FoodBridge – Campus Food Redistribution System

FoodBridge is a modular Python command-line application that connects campus cafeterias with surplus food to nearby NGOs before safe consumption deadlines expire.

## Features
- **Food Donation Management (`modules/food_management.py`):** Register, validate, load, and update food batches stored in CSV.
- **NGO Management (`modules/ngo_management.py`):** Manage NGO demand, storage capacity, urgency, distance, travel time, accepted food categories, and availability.
- **Priority Scoring (`modules/priority_calculator.py`):** Ranks eligible NGOs using `P = 0.40U + 0.35D + 0.25S` with ascending `ngo_id` tie-breaking.
- **Eligibility Filtering & Greedy Allocation (`modules/eligibility.py`, `modules/allocation_engine.py`):** Filters out ineligible or unreachable NGOs and greedily allocates surplus food without over-allocation.
- **Reporting & Safe Persistence (`modules/report.py`, `main.py`):** Appends timestamped allocations with unique IDs to `data/allocations.csv` and rolls back CSV updates if any save step fails.

## Setup & Execution
- **Requirements:** Python 3.8+ (standard library only; no `pip install` needed).
- **Run the CLI application** from the repository root:
  ```bash
  python3 main.py
  ```

## Web Console (`web/`)
A light-theme browser UI over the same modules and CSV files, still standard library only.

- **Run it** from the repository root, then open http://127.0.0.1:8000:
  ```bash
  python3 web/server.py            # add --reset for fresh demo data, --port to change the port
  ```
- **Kitchen view:** cafeteria staff log leftovers (dish, food type, portions, safe-until time, safety check) and follow each batch until it reaches an NGO or expires.
- **Coordinator view:**
  - **Dispatch:** a queue sorted by time left. Selecting a batch previews the real eligibility, priority ranking and greedy split (`P = 0.40U + 0.35D + 0.25S`), shows why other NGOs are excluded, and dispatches through `main.run_allocation` with the same rollback protection as the CLI.
  - **NGOs:** need, storage, distance and priority for each NGO, a pickups on/off switch, and a form to add NGOs.
  - **History:** portions per NGO and per kitchen over the last 7 days, and every saved allocation.
- **Demo data:** if `data/` is empty the server writes demo kitchens, NGOs and batches timed relative to now (`web/demo_data.py`). Past days are replayed through the allocation engine, so the history is consistent. Use "Reset demo data" in the footer or `python3 web/demo_data.py` to start over. `data/` is git-ignored.
- **API:** `GET /api/state`; `POST /api/foods`, `/api/foods/<id>/preview`, `/api/foods/<id>/dispatch`, `/api/foods/<id>/approval`, `/api/ngos`, `/api/ngos/<id>/availability`, `/api/demo/reset`.
