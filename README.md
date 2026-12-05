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
