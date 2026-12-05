import os
import tempfile
import unittest

from modules.ngo_management import (
    load_ngo_data,
    register_ngo,
    save_ngo_data,
    update_ngo_after_allocation,
    validate_ngo,
)


class TestNGOManagement(unittest.TestCase):
    def setUp(self):
        """Runs automatically before EVERY test to give each test a fresh temporary CSV."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_csv = os.path.join(self.temp_dir.name, "ngos.csv")

        self.ngo_1 = {
            "ngo_id": "N001",
            "ngo_name": "Helping Hands",
            "accepted_categories": "vegetarian;vegan",
            "required_quantity": 80,
            "remaining_demand": 80,
            "capacity": 100,
            "remaining_capacity": 100,
            "urgency": 90,
            "distance_km": 3,
            "travel_minutes": 15,
            "available": True,
        }

        self.ngo_2 = {
            "ngo_id": "N002",
            "ngo_name": "Campus Care Shelter",
            "accepted_categories": "vegetarian;cooked",
            "required_quantity": 50,
            "remaining_demand": 50,
            "capacity": 60,
            "remaining_capacity": 60,
            "urgency": 75,
            "distance_km": 4.5,
            "travel_minutes": 20,
            "available": False,
        }

    def tearDown(self):
        """Runs automatically after EVERY test to delete the temporary folder cleanly."""
        self.temp_dir.cleanup()

    def test_1_load_valid_ngo_records(self):
        """1. Loading valid NGO records restores exact values and Python data types."""
        save_ngo_data([self.ngo_1, self.ngo_2], self.test_csv)
        loaded = load_ngo_data(self.test_csv)

        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0]["ngo_id"], "N001")
        self.assertEqual(loaded[0]["required_quantity"], 80)
        self.assertEqual(type(loaded[0]["required_quantity"]), int)
        self.assertEqual(loaded[0]["distance_km"], 3)
        self.assertEqual(type(loaded[0]["distance_km"]), int)
        self.assertEqual(loaded[1]["distance_km"], 4.5)
        self.assertEqual(type(loaded[1]["distance_km"]), float)
        self.assertIs(loaded[0]["available"], True)
        self.assertIs(loaded[1]["available"], False)

    def test_2_register_valid_ngo_preserves_existing(self):
        """2. Registering new NGOs appends them without deleting older records."""
        register_ngo(self.ngo_1, self.test_csv)
        register_ngo(self.ngo_2, self.test_csv)

        loaded = load_ngo_data(self.test_csv)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0]["ngo_id"], "N001")
        self.assertEqual(loaded[1]["ngo_id"], "N002")

    def test_3_reject_duplicate_ngo_ids(self):
        """3. Registering an NGO with an existing ngo_id raises ValueError."""
        register_ngo(self.ngo_1, self.test_csv)

        duplicate_ngo = self.ngo_1.copy()
        duplicate_ngo["ngo_name"] = "Duplicate Shelter"

        with self.assertRaises(ValueError) as error:
            register_ngo(duplicate_ngo, self.test_csv)
        self.assertIn("already exists", str(error.exception))

        # Verify original record was not overwritten
        loaded = load_ngo_data(self.test_csv)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["ngo_name"], "Helping Hands")

    def test_4_reject_invalid_urgency_scores(self):
        """4. Urgency scores below 0, above 100, boolean, or non-numeric are rejected."""
        bad_low = self.ngo_1.copy()
        bad_low["urgency"] = -1
        with self.assertRaises(ValueError):
            validate_ngo(bad_low)

        bad_high = self.ngo_1.copy()
        bad_high["urgency"] = 101
        with self.assertRaises(ValueError):
            validate_ngo(bad_high)

        bad_bool = self.ngo_1.copy()
        bad_bool["urgency"] = True
        with self.assertRaises(ValueError):
            validate_ngo(bad_bool)

        bad_text = self.ngo_1.copy()
        bad_text["urgency"] = "high"
        with self.assertRaises(ValueError):
            validate_ngo(bad_text)

    def test_5_reject_invalid_capacities(self):
        """5. Non-positive capacity and out-of-range remaining capacity are rejected."""
        zero_cap = self.ngo_1.copy()
        zero_cap["capacity"] = 0
        zero_cap["remaining_capacity"] = 0
        with self.assertRaises(ValueError):
            validate_ngo(zero_cap)

        neg_cap = self.ngo_1.copy()
        neg_cap["capacity"] = -50
        neg_cap["remaining_capacity"] = 0
        with self.assertRaises(ValueError):
            validate_ngo(neg_cap)

        over_rem_cap = self.ngo_1.copy()
        over_rem_cap["capacity"] = 100
        over_rem_cap["remaining_capacity"] = 120
        with self.assertRaises(ValueError):
            validate_ngo(over_rem_cap)

        neg_rem_cap = self.ngo_1.copy()
        neg_rem_cap["remaining_capacity"] = -10
        with self.assertRaises(ValueError):
            validate_ngo(neg_rem_cap)

    def test_6_reject_other_invalid_fields(self):
        """6. Empty fields, bad categories, invalid demand, negative travel/distance, and non-bool fail."""
        bad_name = self.ngo_1.copy()
        bad_name["ngo_name"] = "   "
        with self.assertRaises(ValueError):
            validate_ngo(bad_name)

        bad_cat_empty = self.ngo_1.copy()
        bad_cat_empty["accepted_categories"] = ""
        with self.assertRaises(ValueError):
            validate_ngo(bad_cat_empty)

        bad_cat_trailing = self.ngo_1.copy()
        bad_cat_trailing["accepted_categories"] = "vegetarian;"
        with self.assertRaises(ValueError):
            validate_ngo(bad_cat_trailing)

        bad_cat_dup = self.ngo_1.copy()
        bad_cat_dup["accepted_categories"] = "vegetarian;Vegetarian"
        with self.assertRaises(ValueError):
            validate_ngo(bad_cat_dup)

        bad_cat_digits = self.ngo_1.copy()
        bad_cat_digits["accepted_categories"] = "12345"
        with self.assertRaises(ValueError):
            validate_ngo(bad_cat_digits)

        bad_req = self.ngo_1.copy()
        bad_req["required_quantity"] = 0
        bad_req["remaining_demand"] = 0
        with self.assertRaises(ValueError):
            validate_ngo(bad_req)

        bad_demand = self.ngo_1.copy()
        bad_demand["remaining_demand"] = 90
        with self.assertRaises(ValueError):
            validate_ngo(bad_demand)

        bad_dist = self.ngo_1.copy()
        bad_dist["distance_km"] = -2
        with self.assertRaises(ValueError):
            validate_ngo(bad_dist)

        bad_travel = self.ngo_1.copy()
        bad_travel["travel_minutes"] = -5
        with self.assertRaises(ValueError):
            validate_ngo(bad_travel)

        bad_avail = self.ngo_1.copy()
        bad_avail["available"] = "True"
        with self.assertRaises(ValueError):
            validate_ngo(bad_avail)

    def test_7_update_demand_after_allocation(self):
        """7. Allocating food reduces remaining_demand accurately and preserves other NGOs."""
        register_ngo(self.ngo_1, self.test_csv)
        register_ngo(self.ngo_2, self.test_csv)

        updated = update_ngo_after_allocation("N001", 30, self.test_csv)
        self.assertEqual(updated["remaining_demand"], 50)

        # Fulfill exact remaining demand (down to 0 should be allowed)
        fulfilled = update_ngo_after_allocation("N001", 50, self.test_csv)
        self.assertEqual(fulfilled["remaining_demand"], 0)

        # Verify N002 is untouched
        loaded = load_ngo_data(self.test_csv)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0]["remaining_demand"], 0)
        self.assertEqual(loaded[1]["remaining_demand"], 50)

    def test_8_update_capacity_after_allocation_and_reject_excess(self):
        """8. Allocating food reduces remaining_capacity and rejects allocations exceeding limits."""
        register_ngo(self.ngo_1, self.test_csv)

        updated = update_ngo_after_allocation("N001", 30, self.test_csv)
        self.assertEqual(updated["remaining_capacity"], 70)

        loaded = load_ngo_data(self.test_csv)
        self.assertEqual(loaded[0]["remaining_capacity"], 70)

        # Exceeds remaining_demand (50 left)
        with self.assertRaises(ValueError) as error:
            update_ngo_after_allocation("N001", 55, self.test_csv)
        self.assertIn("remaining demand", str(error.exception))

        # Test exceeding remaining_capacity when capacity is tighter than demand
        tight_cap_ngo = self.ngo_1.copy()
        tight_cap_ngo["ngo_id"] = "N003"
        tight_cap_ngo["required_quantity"] = 80
        tight_cap_ngo["remaining_demand"] = 80
        tight_cap_ngo["capacity"] = 40
        tight_cap_ngo["remaining_capacity"] = 40
        register_ngo(tight_cap_ngo, self.test_csv)

        with self.assertRaises(ValueError) as error:
            update_ngo_after_allocation("N003", 50, self.test_csv)
        self.assertIn("remaining capacity", str(error.exception))

        # Verify N003 stayed safely at 80 demand and 40 capacity
        loaded = load_ngo_data(self.test_csv)
        self.assertEqual(loaded[1]["remaining_demand"], 80)
        self.assertEqual(loaded[1]["remaining_capacity"], 40)

        # Reject non-positive allocation and unknown NGO ID
        with self.assertRaises(ValueError):
            update_ngo_after_allocation("N001", 0, self.test_csv)
        with self.assertRaises(ValueError):
            update_ngo_after_allocation("N999", 10, self.test_csv)

    def test_9_handle_missing_or_empty_csv_file(self):
        """9. Missing, empty, or header-only CSV files safely return an empty list."""
        # Case A: File does not exist yet
        missing_path = os.path.join(self.temp_dir.name, "does_not_exist.csv")
        self.assertEqual(load_ngo_data(missing_path), [])

        # Case B: Completely blank 0-byte file
        with open(self.test_csv, "w", encoding="utf-8"):
            pass
        self.assertEqual(load_ngo_data(self.test_csv), [])

        # Case C: Header row only (no NGOs registered yet)
        with open(self.test_csv, "w", encoding="utf-8") as csvfile:
            csvfile.write(
                "ngo_id,ngo_name,accepted_categories,required_quantity,remaining_demand,"
                "capacity,remaining_capacity,urgency,distance_km,travel_minutes,available\n"
            )
        self.assertEqual(load_ngo_data(self.test_csv), [])


if __name__ == "__main__":
    unittest.main()