import unittest

from modules.priority_calculator import (
    calculate_demand_score,
    calculate_distance_score,
    calculate_priority,
    get_sort_key,
    rank_ngos,
)


class TestPriorityCalculator(unittest.TestCase):
    def setUp(self):
        self.ngo_1 = {
            "ngo_id": "N001",
            "urgency": 90,
            "required_quantity": 80,
            "remaining_demand": 80,
            "distance_km": 3,
        }

        self.ngo_2 = {
            "ngo_id": "N002",
            "urgency": 75,
            "required_quantity": 50,
            "remaining_demand": 25,
            "distance_km": 4.5,
        }

    def test_calculate_demand_score(self):
        self.assertEqual(calculate_demand_score(self.ngo_1), 100)
        self.assertEqual(calculate_demand_score(self.ngo_2), 50)

    def test_calculate_distance_score(self):
        self.assertEqual(calculate_distance_score(self.ngo_1), 70)
        self.assertEqual(calculate_distance_score(self.ngo_2), 55)
        self.assertEqual(
            calculate_distance_score({"distance_km": 20}),
            0,
        )

    def test_calculate_priority(self):
        ngo_1_score = calculate_priority(self.ngo_1)
        ngo_2_score = calculate_priority(self.ngo_2)

        self.assertEqual(ngo_1_score, 88.5)
        self.assertEqual(ngo_2_score, 61.25)

    def test_rank_ngos_descending_with_id_tie_breaker(self):
        ranked = rank_ngos([self.ngo_2, self.ngo_1])

        self.assertEqual(ranked[0]["ngo_id"], "N001")
        self.assertEqual(ranked[1]["ngo_id"], "N002")
        self.assertEqual(ranked[0]["priority_score"], 88.5)

    def test_rank_ngos_ties_by_ascending_id(self):
        tied_ngo = self.ngo_1.copy()
        tied_ngo["ngo_id"] = "N003"
        tied_ngo["urgency"] = 90
        tied_ngo["required_quantity"] = 80
        tied_ngo["remaining_demand"] = 80
        tied_ngo["distance_km"] = 3

        ranked = rank_ngos([tied_ngo, self.ngo_1])

        self.assertEqual([ngo["ngo_id"] for ngo in ranked], ["N001", "N003"])

    def test_rank_ngos_does_not_modify_input(self):
        original = self.ngo_1.copy()

        ranked = rank_ngos([self.ngo_1])

        self.assertEqual(self.ngo_1, original)
        self.assertNotIn("priority_score", self.ngo_1)
        self.assertEqual(ranked[0]["priority_score"], 88.5)

    def test_rank_ngos_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            rank_ngos("not a list")

        with self.assertRaises(ValueError):
            rank_ngos([{"ngo_id": ""}])

        with self.assertRaises(ValueError):
            rank_ngos([self.ngo_1, "not an ngo"])

    def test_empty_and_missing_values(self):
        self.assertEqual(rank_ngos([]), [])

        with self.assertRaises(ValueError):
            calculate_demand_score({})

        with self.assertRaises(ValueError):
            calculate_distance_score({})

        with self.assertRaises(ValueError):
            calculate_priority({"urgency": True})

    def test_get_sort_key(self):
        scored = {"priority_score": 75.5, "ngo_id": "N010"}
        self.assertEqual(get_sort_key(scored), (-75.5, "N010"))


if __name__ == "__main__":
    unittest.main()
