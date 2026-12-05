import os
import tempfile
import unittest

from main import run_allocation
from modules.food_management import load_food_data, register_food
from modules.ngo_management import load_ngo_data, register_ngo
from modules.report import (
    get_unallocated_reasons,
    load_allocation_data,
    save_allocation_results,
)


class TestFoodBridgeIntegration(unittest.TestCase):
    def setUp(self):
        """Creates isolated temporary CSV paths before each integration test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.food_csv = os.path.join(self.temp_dir.name, "food_batches.csv")
        self.ngo_csv = os.path.join(self.temp_dir.name, "ngos.csv")
        self.alloc_csv = os.path.join(self.temp_dir.name, "allocations.csv")
        self.current_time = "2026-11-29 13:00"

        self.food_100 = {
            "food_id": "F001",
            "food_name": "Veg Meals",
            "category": "vegetarian",
            "total_quantity": 100,
            "remaining_quantity": 100,
            "safe_until": "2026-11-29 14:00",
            "location": "Cafeteria A",
            "donation_approved": True,
        }

    def tearDown(self):
        """Removes the temporary directory cleanly after each test."""
        self.temp_dir.cleanup()

    def test_1_normal_case_1_100_meals_across_50_30_40_ngos(self):
        """Normal Case 1: 100 meals with NGOs requiring 50, 30, and 40 allocates <= 100."""
        register_food(self.food_100, self.food_csv)

        # Priorities: N001 = 91.0, N002 = 84.5, N003 = 78.0
        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Helping Hands",
                "accepted_categories": "vegetarian;vegan",
                "required_quantity": 50,
                "remaining_demand": 50,
                "capacity": 60,
                "remaining_capacity": 60,
                "urgency": 90,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )
        register_ngo(
            {
                "ngo_id": "N002",
                "ngo_name": "Campus Care",
                "accepted_categories": "vegetarian",
                "required_quantity": 30,
                "remaining_demand": 30,
                "capacity": 50,
                "remaining_capacity": 50,
                "urgency": 80,
                "distance_km": 3,
                "travel_minutes": 20,
                "available": True,
            },
            self.ngo_csv,
        )
        register_ngo(
            {
                "ngo_id": "N003",
                "ngo_name": "Hope Shelter",
                "accepted_categories": "vegetarian;cooked",
                "required_quantity": 40,
                "remaining_demand": 40,
                "capacity": 50,
                "remaining_capacity": 50,
                "urgency": 70,
                "distance_km": 4,
                "travel_minutes": 25,
                "available": True,
            },
            self.ngo_csv,
        )

        result = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime=self.current_time,
            interactive=False,
        )

        total_allocated = sum(a["quantity_allocated"] for a in result["allocations"])
        self.assertLessEqual(total_allocated, 100)
        self.assertEqual(total_allocated, 100)
        self.assertEqual(result["remaining_food"], 0)
        self.assertEqual(
            [(a["ngo_id"], a["quantity_allocated"]) for a in result["allocations"]],
            [("N001", 50), ("N002", 30), ("N003", 20)],
        )

        # Verify persistence across all 3 CSV files
        foods = load_food_data(self.food_csv)
        ngos = load_ngo_data(self.ngo_csv)
        saved_allocs = load_allocation_data(self.alloc_csv)

        self.assertEqual(foods[0]["remaining_quantity"], 0)
        self.assertEqual(ngos[0]["remaining_demand"], 0)
        self.assertEqual(ngos[1]["remaining_demand"], 0)
        self.assertEqual(ngos[2]["remaining_demand"], 20)
        self.assertEqual(len(saved_allocs), 3)
        self.assertEqual(
            [a["allocation_id"] for a in saved_allocs], ["A001", "A002", "A003"]
        )

    def test_2_normal_case_2_higher_priority_considered_first(self):
        """Normal Case 2: Higher-ranked NGOs are allocated first regardless of CSV order."""
        small_food = self.food_100.copy()
        small_food["total_quantity"] = 60
        small_food["remaining_quantity"] = 60
        register_food(small_food, self.food_csv)

        # Register lower-priority NGO first in CSV
        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Low Priority Shelter",
                "accepted_categories": "vegetarian",
                "required_quantity": 50,
                "remaining_demand": 50,
                "capacity": 60,
                "remaining_capacity": 60,
                "urgency": 50,
                "distance_km": 6,
                "travel_minutes": 25,
                "available": True,
            },
            self.ngo_csv,
        )
        register_ngo(
            {
                "ngo_id": "N002",
                "ngo_name": "High Priority Shelter",
                "accepted_categories": "vegetarian",
                "required_quantity": 45,
                "remaining_demand": 45,
                "capacity": 60,
                "remaining_capacity": 60,
                "urgency": 95,
                "distance_km": 1,
                "travel_minutes": 10,
                "available": True,
            },
            self.ngo_csv,
        )

        result = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime=self.current_time,
            interactive=False,
        )

        self.assertEqual(result["allocations"][0]["ngo_id"], "N002")
        self.assertEqual(result["allocations"][0]["quantity_allocated"], 45)
        self.assertEqual(result["allocations"][1]["ngo_id"], "N001")
        self.assertEqual(result["allocations"][1]["quantity_allocated"], 15)
        self.assertEqual(result["remaining_food"], 0)

    def test_3_edge_case_1_highest_priority_misses_deadline(self):
        """Edge Case 1: Highest-ranked NGO exceeding safe_until is skipped for the next NGO."""
        register_food(self.food_100, self.food_csv)

        # Highest priority (urgency 100, distance 1) but travel_minutes=75 misses 14:00 deadline
        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Urgent But Too Slow",
                "accepted_categories": "vegetarian",
                "required_quantity": 100,
                "remaining_demand": 100,
                "capacity": 100,
                "remaining_capacity": 100,
                "urgency": 100,
                "distance_km": 1,
                "travel_minutes": 75,
                "available": True,
            },
            self.ngo_csv,
        )
        # Next eligible NGO arrives at 13:30 <= 14:00
        register_ngo(
            {
                "ngo_id": "N002",
                "ngo_name": "On-Time Shelter",
                "accepted_categories": "vegetarian",
                "required_quantity": 70,
                "remaining_demand": 70,
                "capacity": 80,
                "remaining_capacity": 80,
                "urgency": 75,
                "distance_km": 3,
                "travel_minutes": 30,
                "available": True,
            },
            self.ngo_csv,
        )

        result = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime=self.current_time,
            interactive=False,
        )

        self.assertEqual(len(result["allocations"]), 1)
        self.assertEqual(result["allocations"][0]["ngo_id"], "N002")
        self.assertEqual(result["allocations"][0]["quantity_allocated"], 70)
        self.assertEqual(result["remaining_food"], 30)

        # N001 must remain untouched in CSV
        ngos = load_ngo_data(self.ngo_csv)
        self.assertEqual(ngos[0]["remaining_demand"], 100)
        self.assertEqual(ngos[1]["remaining_demand"], 0)

    def test_4_no_matching_category_and_no_eligible_ngos(self):
        """No matching food category or unavailable NGOs yield zero allocations safely."""
        register_food(self.food_100, self.food_csv)

        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Vegan Only",
                "accepted_categories": "vegan;bakery",
                "required_quantity": 50,
                "remaining_demand": 50,
                "capacity": 60,
                "remaining_capacity": 60,
                "urgency": 85,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )
        register_ngo(
            {
                "ngo_id": "N002",
                "ngo_name": "Closed Shelter",
                "accepted_categories": "vegetarian",
                "required_quantity": 50,
                "remaining_demand": 50,
                "capacity": 60,
                "remaining_capacity": 60,
                "urgency": 90,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": False,
            },
            self.ngo_csv,
        )

        result = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime=self.current_time,
            interactive=False,
        )

        self.assertEqual(result["allocations"], [])
        self.assertEqual(result["remaining_food"], 100)
        self.assertEqual(load_food_data(self.food_csv)[0]["remaining_quantity"], 100)
        self.assertEqual(load_allocation_data(self.alloc_csv), [])

        reasons = get_unallocated_reasons(
            self.food_100, load_ngo_data(self.ngo_csv), [], 100, self.current_time
        )
        self.assertTrue(any("do not accept" in r for r in reasons))
        self.assertTrue(any("unavailable" in r for r in reasons))

    def test_5_zero_available_food(self):
        """A food batch with zero remaining quantity does not allocate or create CSV rows."""
        empty_food = self.food_100.copy()
        empty_food["remaining_quantity"] = 0
        register_food(empty_food, self.food_csv)

        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Helping Hands",
                "accepted_categories": "vegetarian",
                "required_quantity": 50,
                "remaining_demand": 50,
                "capacity": 50,
                "remaining_capacity": 50,
                "urgency": 90,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )

        result = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime=self.current_time,
            interactive=False,
        )

        self.assertEqual(result["allocations"], [])
        self.assertEqual(result["remaining_food"], 0)
        self.assertEqual(load_allocation_data(self.alloc_csv), [])

    def test_6_ngo_capacity_lower_than_demand(self):
        """Allocation is capped at remaining_capacity and updates both demand and capacity."""
        register_food(self.food_100, self.food_csv)

        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Small Fridge NGO",
                "accepted_categories": "vegetarian",
                "required_quantity": 80,
                "remaining_demand": 80,
                "capacity": 35,
                "remaining_capacity": 35,
                "urgency": 90,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )

        result = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime=self.current_time,
            interactive=False,
        )

        self.assertEqual(result["allocations"][0]["quantity_allocated"], 35)
        self.assertEqual(result["remaining_food"], 65)

        ngo = load_ngo_data(self.ngo_csv)[0]
        self.assertEqual(ngo["remaining_demand"], 45)
        self.assertEqual(ngo["remaining_capacity"], 0)
        self.assertEqual(load_food_data(self.food_csv)[0]["remaining_quantity"], 65)

    def test_7_repeated_allocation_runs_and_csv_persistence(self):
        """Repeated runs append new unique allocation IDs, keep old history, and prevent re-allocating spent stock."""
        register_food(self.food_100, self.food_csv)

        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "First NGO",
                "accepted_categories": "vegetarian",
                "required_quantity": 40,
                "remaining_demand": 40,
                "capacity": 50,
                "remaining_capacity": 50,
                "urgency": 85,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )

        # Run 1: allocates 40, leaves 60
        run_1 = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime="2026-11-29 13:00",
            interactive=False,
        )
        self.assertEqual(run_1["remaining_food"], 60)
        self.assertEqual(run_1["allocations"][0]["allocation_id"], "A001")

        # Register a second NGO and run again 10 minutes later
        register_ngo(
            {
                "ngo_id": "N002",
                "ngo_name": "Second NGO",
                "accepted_categories": "vegetarian",
                "required_quantity": 60,
                "remaining_demand": 60,
                "capacity": 70,
                "remaining_capacity": 70,
                "urgency": 80,
                "distance_km": 3,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )

        # Run 2: allocates remaining 60, leaves 0
        run_2 = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime="2026-11-29 13:10",
            interactive=False,
        )
        self.assertEqual(run_2["remaining_food"], 0)
        self.assertEqual(run_2["allocations"][0]["allocation_id"], "A002")

        # Run 3: batch is now empty -> must NOT allocate again or add rows
        run_3 = run_allocation(
            food_id="F001",
            food_file=self.food_csv,
            ngo_file=self.ngo_csv,
            allocation_file=self.alloc_csv,
            current_datetime="2026-11-29 13:20",
            interactive=False,
        )
        self.assertEqual(run_3["allocations"], [])

        # Confirm both historical records persisted intact
        history = load_allocation_data(self.alloc_csv)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["allocation_id"], "A001")
        self.assertEqual(history[0]["quantity_allocated"], 40)
        self.assertEqual(history[1]["allocation_id"], "A002")
        self.assertEqual(history[1]["quantity_allocated"], 60)

    def test_8_duplicate_allocation_prevention_and_rollback_consistency(self):
        """Duplicate allocation records are rejected and failed saves roll back food and NGO CSVs."""
        register_food(self.food_100, self.food_csv)
        register_ngo(
            {
                "ngo_id": "N001",
                "ngo_name": "Helping Hands",
                "accepted_categories": "vegetarian",
                "required_quantity": 50,
                "remaining_demand": 50,
                "capacity": 50,
                "remaining_capacity": 50,
                "urgency": 90,
                "distance_km": 2,
                "travel_minutes": 15,
                "available": True,
            },
            self.ngo_csv,
        )

        # Test duplicate allocation rejection directly in report module
        sample_alloc = [
            {
                "food_id": "F001",
                "ngo_id": "N001",
                "quantity_allocated": 50,
                "priority_score": 91.0,
                "status": "allocated",
            }
        ]
        save_allocation_results(sample_alloc, self.alloc_csv, "2026-11-29 13:00")
        with self.assertRaises(ValueError):
            save_allocation_results(sample_alloc, self.alloc_csv, "2026-11-29 13:00")

        # Simulate a failed allocation write by passing an invalid directory path as allocation_file
        bad_alloc_path = self.temp_dir.name
        with self.assertRaises(RuntimeError):
            run_allocation(
                food_id="F001",
                food_file=self.food_csv,
                ngo_file=self.ngo_csv,
                allocation_file=bad_alloc_path,
                current_datetime="2026-11-29 13:05",
                interactive=False,
            )

        # Verify rollback kept food and NGO CSVs untouched at original values
        self.assertEqual(load_food_data(self.food_csv)[0]["remaining_quantity"], 100)
        self.assertEqual(load_ngo_data(self.ngo_csv)[0]["remaining_demand"], 50)
        self.assertEqual(load_ngo_data(self.ngo_csv)[0]["remaining_capacity"], 50)


if __name__ == "__main__":
    unittest.main()