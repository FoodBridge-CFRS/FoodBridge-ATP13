import os
import tempfile
import unittest

from modules.food_management import (
    load_food_data,
    register_food,
    save_food_data,
    update_food_quantity,
    validate_food,
)


class TestFoodManagement(unittest.TestCase):
    def setUp(self):
        """Runs automatically before EVERY test to give each test a fresh temporary CSV."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_csv = os.path.join(self.temp_dir.name, "food_batches.csv")

        self.food_1 = {
            "food_id": "F001",
            "food_name": "Veg Meals",
            "category": "vegetarian",
            "total_quantity": 100,
            "remaining_quantity": 100,
            "safe_until": "2026-11-28 14:00",
            "location": "Cafeteria A",
            "donation_approved": True,
        }

        self.food_2 = {
            "food_id": "F002",
            "food_name": "Fruit Boxes",
            "category": "vegan",
            "total_quantity": 50,
            "remaining_quantity": 50,
            "safe_until": "2026-11-28 18:30",
            "location": "Hostel Mess 2",
            "donation_approved": False,
        }

    def tearDown(self):
        """Runs automatically after EVERY test to delete the temporary folder cleanly."""
        self.temp_dir.cleanup()

    def test_1_load_valid_food_records(self):
        """1. Loading valid food records restores exact values and Python data types."""
        save_food_data([self.food_1, self.food_2], self.test_csv)
        loaded = load_food_data(self.test_csv)

        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0]["food_id"], "F001")
        self.assertEqual(loaded[0]["total_quantity"], 100)
        self.assertEqual(type(loaded[0]["total_quantity"]), int)
        self.assertIs(loaded[0]["donation_approved"], True)
        self.assertIs(loaded[1]["donation_approved"], False)

    def test_2_register_valid_donation_preserves_existing(self):
        """2. Registering new donations appends them without deleting older records."""
        register_food(self.food_1, self.test_csv)
        register_food(self.food_2, self.test_csv)

        loaded = load_food_data(self.test_csv)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0]["food_id"], "F001")
        self.assertEqual(loaded[1]["food_id"], "F002")

    def test_3_reject_duplicate_food_ids(self):
        """3. Registering a food batch with an existing food_id raises ValueError."""
        register_food(self.food_1, self.test_csv)

        duplicate_food = self.food_1.copy()
        duplicate_food["food_name"] = "Extra Meals"

        with self.assertRaises(ValueError) as error:
            register_food(duplicate_food, self.test_csv)
        self.assertIn("already exists", str(error.exception))

        # Verify original record was not overwritten
        loaded = load_food_data(self.test_csv)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["food_name"], "Veg Meals")

    def test_4_reject_invalid_quantities_and_fields(self):
        """4. Invalid quantities, dates, empty fields, and non-boolean approvals are rejected."""
        # Zero total quantity
        bad_zero = self.food_1.copy()
        bad_zero["total_quantity"] = 0
        bad_zero["remaining_quantity"] = 0
        with self.assertRaises(ValueError):
            validate_food(bad_zero)

        # Negative total quantity
        bad_neg = self.food_1.copy()
        bad_neg["total_quantity"] = -20
        bad_neg["remaining_quantity"] = 0
        with self.assertRaises(ValueError):
            validate_food(bad_neg)

        # Remaining quantity larger than total quantity
        bad_over = self.food_1.copy()
        bad_over["total_quantity"] = 50
        bad_over["remaining_quantity"] = 60
        with self.assertRaises(ValueError):
            validate_food(bad_over)

        # Negative remaining quantity
        bad_rem_neg = self.food_1.copy()
        bad_rem_neg["remaining_quantity"] = -5
        with self.assertRaises(ValueError):
            validate_food(bad_rem_neg)

        # Wrong date format (DD-MM-YYYY instead of YYYY-MM-DD HH:MM)
        bad_date = self.food_1.copy()
        bad_date["safe_until"] = "28-11-2026 14:00"
        with self.assertRaises(ValueError):
            validate_food(bad_date)

        # Non-boolean donation_approved
        bad_bool = self.food_1.copy()
        bad_bool["donation_approved"] = "Yes"
        with self.assertRaises(ValueError):
            validate_food(bad_bool)

        # Blank food_name / category
        bad_name = self.food_1.copy()
        bad_name["food_name"] = "   "
        with self.assertRaises(ValueError):
            validate_food(bad_name)

        bad_category = self.food_1.copy()
        bad_category["category"] = ""
        with self.assertRaises(ValueError):
            validate_food(bad_category)

    def test_5_update_remaining_quantity_correctly(self):
        """5. Subtracting allocated quantity updates only that batch and preserves all others."""
        register_food(self.food_1, self.test_csv)
        register_food(self.food_2, self.test_csv)

        updated = update_food_quantity("F001", 35, self.test_csv)
        self.assertEqual(updated["remaining_quantity"], 65)

        # Subtract exact remaining amount (down to 0 should be allowed)
        emptied = update_food_quantity("F001", 65, self.test_csv)
        self.assertEqual(emptied["remaining_quantity"], 0)

        # Verify F002 is untouched
        loaded = load_food_data(self.test_csv)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0]["remaining_quantity"], 0)
        self.assertEqual(loaded[1]["remaining_quantity"], 50)

    def test_6_prevent_negative_remaining_quantity(self):
        """6. Attempting to subtract more than remaining stock raises ValueError without altering CSV."""
        register_food(self.food_1, self.test_csv)

        with self.assertRaises(ValueError) as error:
            update_food_quantity("F001", 101, self.test_csv)
        self.assertIn("Cannot subtract", str(error.exception))

        # Verify stock stayed safely at 100
        loaded = load_food_data(self.test_csv)
        self.assertEqual(loaded[0]["remaining_quantity"], 100)

        # Also reject non-positive subtraction amounts and unknown IDs
        with self.assertRaises(ValueError):
            update_food_quantity("F001", 0, self.test_csv)
        with self.assertRaises(ValueError):
            update_food_quantity("F999", 10, self.test_csv)

    def test_7_handle_missing_or_empty_csv_file(self):
        """7. Missing, empty, or header-only CSV files safely return an empty list."""
        # Case A: File does not exist yet
        missing_path = os.path.join(self.temp_dir.name, "does_not_exist.csv")
        self.assertEqual(load_food_data(missing_path), [])

        # Case B: Completely blank 0-byte file
        with open(self.test_csv, "w", encoding="utf-8"):
            pass
        self.assertEqual(load_food_data(self.test_csv), [])

        # Case C: Header row only (no food batches yet)
        with open(self.test_csv, "w", encoding="utf-8") as csvfile:
            csvfile.write(
                "food_id,food_name,category,total_quantity,remaining_quantity,safe_until,location,donation_approved\n"
            )
        self.assertEqual(load_food_data(self.test_csv), [])


if __name__ == "__main__":
    unittest.main()