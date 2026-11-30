import unittest

from luggage_analyzer import analyze_luggage
from models import Item, Luggage


class AnalyzeLuggageTests(unittest.TestCase):
    def setUp(self):
        self.luggage = Luggage("Kabinski kovček", 2500, 10_000)
        self.items = [
            Item("Majica", "Oblačila", 2, 180),
            Item("Kavbojke", "Oblačila", 1, 650),
            Item("Prenosnik", "Elektronika", 1, 1500),
        ]

    def test_item_weight_uses_quantity(self):
        item = Item("Majica", "Oblačila", 3, 180)
        self.assertEqual(item.weight_g, 540)
        self.assertEqual(analyze_luggage(self.luggage, [item])["items_weight_g"], 540)

    def test_sums_items(self):
        self.assertEqual(analyze_luggage(self.luggage, self.items)["items_weight_g"], 2510)

    def test_adds_empty_luggage_weight(self):
        result = analyze_luggage(self.luggage, self.items)
        self.assertEqual(result["empty_luggage_weight_g"], 2500)
        self.assertEqual(result["total_weight_g"], 5010)
        self.assertEqual(result["max_weight_g"], 10_000)

    def test_below_limit_has_remaining_weight(self):
        result = analyze_luggage(self.luggage, self.items)
        self.assertFalse(result["is_overweight"])
        self.assertEqual(result["remaining_weight_g"], 4990)
        self.assertEqual(result["overweight_g"], 0)

    def test_above_limit_reports_overweight(self):
        result = analyze_luggage(Luggage("Kabinski kovček", 2500, 4000), self.items)
        self.assertTrue(result["is_overweight"])
        self.assertEqual(result["total_weight_g"], 5010)
        self.assertEqual(result["remaining_weight_g"], 0)
        self.assertEqual(result["overweight_g"], 1010)

    def test_exact_limit_is_allowed(self):
        result = analyze_luggage(Luggage("Kabinski kovček", 2500, 5010), self.items)
        self.assertFalse(result["is_overweight"])
        self.assertEqual(result["remaining_weight_g"], 0)
        self.assertEqual(result["overweight_g"], 0)
        self.assertEqual(result["utilization_percent"], 100)

    def test_calculates_utilization_percentage(self):
        self.assertEqual(analyze_luggage(self.luggage, self.items)["utilization_percent"], 50.1)

    def test_utilization_can_exceed_one_hundred_percent(self):
        result = analyze_luggage(Luggage("Kabinski kovček", 2500, 4000), self.items)
        self.assertEqual(result["utilization_percent"], 125.25)

    def test_groups_weights_by_category(self):
        result = analyze_luggage(self.luggage, self.items)
        self.assertCountEqual(
            result["category_weights"],
            [
                {"category": "Oblačila", "weight_g": 1010},
                {"category": "Elektronika", "weight_g": 1500},
            ],
        )

    def test_heaviest_item_uses_total_row_weight(self):
        items = [Item("Majica", "Oblačila", 3, 180), Item("Polnilnik", "Elektronika", 1, 300)]
        result = analyze_luggage(self.luggage, items)
        self.assertEqual(result["heaviest_item"], {"name": "Majica", "quantity": 3, "weight_g": 540})

    def test_identifies_heaviest_category(self):
        result = analyze_luggage(self.luggage, self.items)
        self.assertEqual(result["heaviest_category"], {"category": "Elektronika", "weight_g": 1500})

    def test_empty_list_uses_only_the_luggage_weight(self):
        result = analyze_luggage(self.luggage, [])
        self.assertEqual(result["total_items_quantity"], 0)
        self.assertEqual(result["items_weight_g"], 0)
        self.assertEqual(result["total_weight_g"], 2500)
        self.assertEqual(result["category_weights"], [])
        self.assertIsNone(result["heaviest_item"])
        self.assertIsNone(result["heaviest_category"])

    def test_empty_luggage_can_be_overweight(self):
        result = analyze_luggage(Luggage("Kabinski kovček", 2500, 2000), [])
        self.assertTrue(result["is_overweight"])
        self.assertEqual(result["overweight_g"], 500)
        self.assertEqual(result["remaining_weight_g"], 0)

    def test_counts_units_instead_of_rows(self):
        self.assertEqual(analyze_luggage(self.luggage, self.items)["total_items_quantity"], 4)

    def test_zero_weight_items_are_counted(self):
        result = analyze_luggage(self.luggage, [Item("Vrečka", "Drugo", 4, 0)])
        self.assertEqual(result["total_items_quantity"], 4)
        self.assertEqual(result["items_weight_g"], 0)
        self.assertEqual(result["heaviest_item"], {"name": "Vrečka", "quantity": 4, "weight_g": 0})
        self.assertEqual(result["category_weights"], [{"category": "Drugo", "weight_g": 0}])

    def test_equal_weights_keep_first_item_and_category(self):
        items = [Item("Prvi", "Prva", 2, 100), Item("Drugi", "Druga", 1, 200)]
        result = analyze_luggage(self.luggage, items)
        self.assertEqual(result["heaviest_item"]["name"], "Prvi")
        self.assertEqual(result["heaviest_category"]["category"], "Prva")
