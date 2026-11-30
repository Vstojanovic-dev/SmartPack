import unittest
from copy import deepcopy

from default_data import DEFAULT_ITEMS, LUGGAGE_PRESETS
from models import (
    MAX_ITEMS,
    MAX_QUANTITY,
    MAX_TEXT_LENGTH,
    MAX_WEIGHT_G,
    Item,
    Luggage,
    ValidationError,
    validate_analysis_input,
)


class ValidateAnalysisInputTests(unittest.TestCase):
    def setUp(self):
        self.request = {
            "luggage": {"type": "Kabinski kovček", "empty_weight_g": 2500, "max_weight_g": 10_000},
            "items": [{"name": "Športni copati", "category": "Obutev", "quantity": 1, "unit_weight_g": 800}],
        }

    def test_valid_input_becomes_models_and_remains_unchanged(self):
        original = deepcopy(self.request)
        luggage, items = validate_analysis_input(self.request)
        self.assertEqual(luggage, Luggage("Kabinski kovček", 2500, 10_000))
        self.assertEqual(items, [Item("Športni copati", "Obutev", 1, 800)])
        self.assertEqual(self.request, original)

    def test_all_presets_and_default_items_are_valid(self):
        self.request["items"] = list(DEFAULT_ITEMS)
        self.assertEqual(len(DEFAULT_ITEMS), 12)
        for kind, (empty_g, max_g) in LUGGAGE_PRESETS.items():
            with self.subTest(kind=kind):
                self.request["luggage"] = {"type": kind, "empty_weight_g": empty_g, "max_weight_g": max_g}
                luggage, items = validate_analysis_input(self.request)
                self.assertEqual(luggage, Luggage(kind, empty_g, max_g))
                self.assertEqual(len(items), 12)

    def test_rejects_negative_weight(self):
        self.request["items"][0]["unit_weight_g"] = -1
        with self.assertRaises(ValidationError):
            validate_analysis_input(self.request)
        self.request["items"][0]["unit_weight_g"] = 1
        self.request["luggage"]["empty_weight_g"] = -1
        with self.assertRaises(ValidationError):
            validate_analysis_input(self.request)

    def test_rejects_invalid_quantities(self):
        for value in (-1, 0, 1.5, 1.0, "2", True, MAX_QUANTITY + 1):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.request["items"][0]["quantity"] = value
                validate_analysis_input(self.request)

    def test_rejects_blank_or_invalid_text(self):
        for section, key in (
            (self.request["luggage"], "type"),
            (self.request["items"][0], "name"),
            (self.request["items"][0], "category"),
        ):
            original = section[key]
            for value in ("", " \t", 42, "ž" * (MAX_TEXT_LENGTH + 1), "\ud800"):
                with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                    section[key] = value
                    validate_analysis_input(self.request)
            section[key] = original

    def test_rejects_nonpositive_maximum_weight(self):
        for value in (0, -1):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.request["luggage"]["max_weight_g"] = value
                validate_analysis_input(self.request)

    def test_rejects_missing_data(self):
        for section in (self.request, self.request["luggage"], self.request["items"][0]):
            for key in list(section):
                original = section.pop(key)
                with self.subTest(key=key), self.assertRaises(ValidationError):
                    validate_analysis_input(self.request)
                section[key] = original

    def test_rejects_incorrect_container_types(self):
        with self.assertRaises(ValidationError):
            validate_analysis_input([])
        for key, value in (("luggage", []), ("items", {}), ("items", ["Majica"])):
            with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                validate_analysis_input(dict(self.request, **{key: value}))

    def test_rejects_noninteger_nonfinite_and_out_of_range_weights(self):
        for section, key in (
            (self.request["luggage"], "empty_weight_g"),
            (self.request["luggage"], "max_weight_g"),
            (self.request["items"][0], "unit_weight_g"),
        ):
            original = section[key]
            for value in (False, "100", 1.5, float("nan"), float("inf"), float("-inf"), MAX_WEIGHT_G + 1):
                with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                    section[key] = value
                    validate_analysis_input(self.request)
            section[key] = original

    def test_rejects_too_many_items(self):
        self.request["items"] *= MAX_ITEMS + 1
        with self.assertRaises(ValidationError):
            validate_analysis_input(self.request)

    def test_allows_empty_luggage_and_empty_weight_above_limit(self):
        self.request["items"] = []
        self.request["luggage"]["max_weight_g"] = 2000
        luggage, items = validate_analysis_input(self.request)
        self.assertEqual(luggage, Luggage("Kabinski kovček", 2500, 2000))
        self.assertEqual(items, [])

    def test_allows_upper_limits_and_zero_weight(self):
        self.request["luggage"]["empty_weight_g"] = 0
        self.request["luggage"]["max_weight_g"] = MAX_WEIGHT_G
        self.request["items"][0].update(name="ž" * MAX_TEXT_LENGTH, quantity=MAX_QUANTITY, unit_weight_g=0)
        self.request["items"] *= MAX_ITEMS
        luggage, items = validate_analysis_input(self.request)
        self.assertEqual(luggage.empty_weight_g, 0)
        self.assertEqual(len(items), MAX_ITEMS)
        self.assertEqual(items[0].quantity, MAX_QUANTITY)
        self.assertEqual(items[0].unit_weight_g, 0)
