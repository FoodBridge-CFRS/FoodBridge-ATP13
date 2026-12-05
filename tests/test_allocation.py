import unittest

from modules.allocation_engine import allocate_food
from modules.eligibility import filter_eligible_ngos
from modules.priority_calculator import rank_ngos


class TestEligibilityAndAllocation(unittest.TestCase):
    def setUp(self):
        """Creates sample food and NGO records matching Members 1, 2, and 3 schemas."""
        self.current_time = "2026-11-28 13:00"

        self.food_batch = {
            "food_id": "F001",
            "food_name": "Veg Meals",
            "category": "vegetarian",
            "total_quantity": 100,
            "remaining_quantity": 100,
            "safe_until": "2026-11-28 14:00",
            "location": "Cafeteria A",
            "donation_approved": True,
        }

        # High priority: U=90, D=100, S=80 -> P = 36 + 35 + 20 = 91.0
        self.ngo_high = {
            "ngo_id": "N001",
            "ngo_name": "Helping Hands",
            "accepted_categories": "vegetarian;vegan",
            "required_quantity": 60,
            "remaining_demand": 60,
            "capacity": 80,
            "remaining_capacity": 80,
            "urgency": 90,
            "distance_km": 2,
            "travel_minutes": 20,
            "available": True,
        }

        # Medium priority: U=70, D=100, S=60 -> P = 28 + 35 + 15 = 78.0
        self.ngo_med = {
            "ngo_id": "N002",
            "ngo_name": "Campus Care Shelter",
            "accepted_categories": "vegetarian;cooked",
            "required_quantity": 50,
            "remaining_demand": 50,
            "capacity": 60,
            "remaining_capacity": 60,
            "urgency": 70,
            "distance_km": 4,
            "travel_minutes": 30,
            "available": True,
        }

        # Low priority: U=50, D=100, S=50 -> P = 20 + 35 + 12.5 = 67.5
        self.ngo_low = {
            "ngo_id": "N003",
            "ngo_name": "City Food Bank",
            "accepted_categories": "vegetarian",
            "required_quantity": 40,
            "remaining_demand": 40,
            "capacity": 50,
            "remaining_capacity": 50,
            "urgency": 50,
            "distance_km": 5,
            "travel_minutes": 40,
            "available": True,
        }

    def test_1_normal_allocation_across_multiple_ngos(self):
        """1. Food is allocated cleanly across multiple eligible NGOs and quantities update."""
        eligible = filter_eligible_ngos(
            self.food_batch, [self.ngo_med, self.ngo_high], self.current_time
        )
        ranked = rank_ngos(eligible)
        result = allocate_food(self.food_batch, ranked)

        self.assertEqual(len(result["allocations"]), 2)
        self.assertEqual(
            result["allocations"][0],
            {
                "food_id": "F001",
                "ngo_id": "N001",
                "quantity_allocated": 60,
                "priority_score": 91.0,
                "status": "allocated",
            },
        )
        self.assertEqual(
            result["allocations"][1],
            {
                "food_id": "F001",
                "ngo_id": "N002",
                "quantity_allocated": 40,
                "priority_score": 78.0,
                "status": "allocated",
            },
        )
        self.assertEqual(result["remaining_food"], 0)
        self.assertEqual(result["updated_ngos"][0]["remaining_demand"], 0)
        self.assertEqual(result["updated_ngos"][0]["remaining_capacity"], 20)
        self.assertEqual(result["updated_ngos"][1]["remaining_demand"], 10)
        self.assertEqual(result["updated_ngos"][1]["remaining_capacity"], 20)

    def test_2_higher_priority_ngos_receive_food_first_and_tie_break(self):
        """2. Highest-priority NGO is served first; equal priorities break ties by ngo_id."""
        limited_food = self.food_batch.copy()
        limited_food["remaining_quantity"] = 55

        # Pass in reverse priority order to confirm ranking puts N001 first
        eligible = filter_eligible_ngos(
            limited_food, [self.ngo_low, self.ngo_med, self.ngo_high], self.current_time
        )
        ranked = rank_ngos(eligible)
        result = allocate_food(limited_food, ranked)

        self.assertEqual(len(result["allocations"]), 1)
        self.assertEqual(result["allocations"][0]["ngo_id"], "N001")
        self.assertEqual(result["allocations"][0]["quantity_allocated"], 55)
        self.assertEqual(result["remaining_food"], 0)

        # Equal priority scores: N001 should receive food before N002
        tie_ngo_2 = self.ngo_high.copy()
        tie_ngo_2["ngo_id"] = "N002"
        tie_ranked = rank_ngos([tie_ngo_2, self.ngo_high])
        tie_result = allocate_food(limited_food, tie_ranked)

        self.assertEqual(len(tie_result["allocations"]), 1)
        self.assertEqual(tie_result["allocations"][0]["ngo_id"], "N001")
        self.assertEqual(tie_result["allocations"][0]["quantity_allocated"], 55)

    def test_3_ngo_skipped_when_deadline_cannot_be_met(self):
        """3. NGOs that cannot arrive by safe_until are filtered out; exact boundary is allowed."""
        # Current time 13:00, safe_until 14:00 -> max 60 travel minutes allowed
        exact_boundary_ngo = self.ngo_high.copy()
        exact_boundary_ngo["ngo_id"] = "N010"
        exact_boundary_ngo["travel_minutes"] = 60  # Arrives 14:00 (eligible)

        too_late_ngo = self.ngo_med.copy()
        too_late_ngo["ngo_id"] = "N011"
        too_late_ngo["travel_minutes"] = 61  # Arrives 14:01 (ineligible)

        eligible = filter_eligible_ngos(
            self.food_batch, [exact_boundary_ngo, too_late_ngo], self.current_time
        )
        self.assertEqual([ngo["ngo_id"] for ngo in eligible], ["N010"])

        ranked = rank_ngos(eligible)
        result = allocate_food(self.food_batch, ranked)
        self.assertEqual(len(result["allocations"]), 1)
        self.assertEqual(result["allocations"][0]["ngo_id"], "N010")

    def test_4_allocation_limited_by_remaining_capacity(self):
        """4. Allocation never exceeds an NGO's remaining capacity even if demand is higher."""
        tight_cap_ngo = self.ngo_high.copy()
        tight_cap_ngo["required_quantity"] = 80
        tight_cap_ngo["remaining_demand"] = 80
        tight_cap_ngo["capacity"] = 30
        tight_cap_ngo["remaining_capacity"] = 30

        eligible = filter_eligible_ngos(
            self.food_batch, [tight_cap_ngo], self.current_time
        )
        ranked = rank_ngos(eligible)
        result = allocate_food(self.food_batch, ranked)

        self.assertEqual(result["allocations"][0]["quantity_allocated"], 30)
        self.assertEqual(result["remaining_food"], 70)
        self.assertEqual(result["updated_ngos"][0]["remaining_capacity"], 0)
        self.assertEqual(result["updated_ngos"][0]["remaining_demand"], 50)

    def test_5_allocation_limited_by_remaining_demand(self):
        """5. Allocation never exceeds an NGO's remaining demand even if capacity is higher."""
        small_demand_ngo = self.ngo_high.copy()
        small_demand_ngo["required_quantity"] = 25
        small_demand_ngo["remaining_demand"] = 25
        small_demand_ngo["capacity"] = 90
        small_demand_ngo["remaining_capacity"] = 90

        eligible = filter_eligible_ngos(
            self.food_batch, [small_demand_ngo], self.current_time
        )
        ranked = rank_ngos(eligible)
        result = allocate_food(self.food_batch, ranked)

        self.assertEqual(result["allocations"][0]["quantity_allocated"], 25)
        self.assertEqual(result["remaining_food"], 75)
        self.assertEqual(result["updated_ngos"][0]["remaining_demand"], 0)
        self.assertEqual(result["updated_ngos"][0]["remaining_capacity"], 65)

    def test_6_zero_food_quantity(self):
        """6. Zero remaining food produces empty allocations and consistent return structure."""
        empty_food = self.food_batch.copy()
        empty_food["remaining_quantity"] = 0

        ranked = rank_ngos([self.ngo_high, self.ngo_med])
        result = allocate_food(empty_food, ranked)

        self.assertEqual(result["allocations"], [])
        self.assertEqual(result["remaining_food"], 0)
        self.assertEqual(len(result["updated_ngos"]), 2)
        self.assertEqual(result["updated_ngos"][0]["remaining_demand"], 60)

    def test_7_no_eligible_ngos_and_eligibility_filters(self):
        """7. Ineligible NGOs (wrong category, unavailable, zero demand/cap, unapproved food) are excluded."""
        wrong_category = self.ngo_high.copy()
        wrong_category["ngo_id"] = "N101"
        wrong_category["accepted_categories"] = "vegan;bakery"

        unavailable = self.ngo_high.copy()
        unavailable["ngo_id"] = "N102"
        unavailable["available"] = False

        zero_demand = self.ngo_high.copy()
        zero_demand["ngo_id"] = "N103"
        zero_demand["remaining_demand"] = 0

        zero_capacity = self.ngo_high.copy()
        zero_capacity["ngo_id"] = "N104"
        zero_capacity["remaining_capacity"] = 0

        eligible = filter_eligible_ngos(
            self.food_batch,
            [wrong_category, unavailable, zero_demand, zero_capacity],
            self.current_time,
        )
        self.assertEqual(eligible, [])

        result = allocate_food(self.food_batch, eligible)
        self.assertEqual(
            result,
            {
                "allocations": [],
                "remaining_food": 100,
                "updated_ngos": [],
            },
        )

        # Unapproved food batch must also yield zero eligible NGOs
        unapproved_food = self.food_batch.copy()
        unapproved_food["donation_approved"] = False
        self.assertEqual(
            filter_eligible_ngos(unapproved_food, [self.ngo_high], self.current_time),
            [],
        )

    def test_8_no_over_allocation_and_originals_unmodified(self):
        """8. Total allocations never exceed available food, and input records stay untouched."""
        small_food = self.food_batch.copy()
        small_food["remaining_quantity"] = 85

        eligible = filter_eligible_ngos(
            small_food, [self.ngo_high, self.ngo_med, self.ngo_low], self.current_time
        )
        ranked = rank_ngos(eligible)
        result = allocate_food(small_food, ranked)

        total_allocated = 0
        for item in result["allocations"]:
            total_allocated += item["quantity_allocated"]

        self.assertEqual(total_allocated, 85)
        self.assertLessEqual(total_allocated, small_food["remaining_quantity"])
        self.assertEqual(result["remaining_food"], 0)

        # Verify no NGO has negative remaining demand or capacity
        for ngo in result["updated_ngos"]:
            self.assertGreaterEqual(ngo["remaining_demand"], 0)
            self.assertGreaterEqual(ngo["remaining_capacity"], 0)

        # Verify original input dictionaries were NOT mutated
        self.assertEqual(small_food["remaining_quantity"], 85)
        self.assertEqual(self.ngo_high["remaining_demand"], 60)
        self.assertEqual(self.ngo_high["remaining_capacity"], 80)
        self.assertEqual(self.ngo_med["remaining_demand"], 50)

    def test_9_optional_transport_capacity_and_invalid_inputs(self):
        """9. Respects optional transport_capacity if present and rejects invalid inputs."""
        # Optional transport_capacity supplied by integration on food batch
        food_with_van = self.food_batch.copy()
        food_with_van["transport_capacity"] = 45
        ranked = rank_ngos([self.ngo_high])
        result = allocate_food(food_with_van, ranked)

        self.assertEqual(result["allocations"][0]["quantity_allocated"], 45)
        self.assertEqual(result["remaining_food"], 55)

        # Invalid inputs raise ValueError
        with self.assertRaises(ValueError):
            filter_eligible_ngos(self.food_batch, "not a list", self.current_time)
        with self.assertRaises(ValueError):
            filter_eligible_ngos(self.food_batch, [self.ngo_high], "28-11-2026 13:00")
        with self.assertRaises(ValueError):
            allocate_food(self.food_batch, "not a list")


if __name__ == "__main__":
    unittest.main()