"""Streamlit behavior with a mocked Named Pipes client."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

import pipe_client
from default_data import DEFAULT_ITEMS


APP = Path(__file__).resolve().parents[1] / "app.py"
ANALYSIS = {
    "total_items_quantity": 4,
    "items_weight_g": 2510,
    "empty_luggage_weight_g": 2500,
    "total_weight_g": 5010,
    "max_weight_g": 10000,
    "remaining_weight_g": 4990,
    "overweight_g": 0,
    "utilization_percent": 50.1,
    "is_overweight": False,
    "category_weights": [
        {"category": "Oblačila", "weight_g": 1010},
        {"category": "Elektronika", "weight_g": 1500},
    ],
    "heaviest_item": {"name": "Prenosnik", "quantity": 1, "weight_g": 1500},
    "heaviest_category": {"category": "Elektronika", "weight_g": 1500},
}


class AppTests(unittest.TestCase):
    def setUp(self):
        client = patch.object(pipe_client, "analyze_luggage", return_value=ANALYSIS)
        self.client = client.start()
        self.addCleanup(client.stop)
        self.app = AppTest.from_file(str(APP)).run()
        self.assertFalse(self.app.exception)

    def submit(self):
        self.app.button(key="analyze_luggage").click().run()
        self.assertFalse(self.app.exception)

    def edit(self, *, edited=None, added=None, deleted=None):
        key = f"items_editor_{self.app.session_state['editor_version']}"
        self.app.session_state[key] = {
            "edited_rows": edited or {},
            "added_rows": added or [],
            "deleted_rows": deleted or [],
        }
        self.app.run()
        self.assertFalse(self.app.exception)

    def test_opens_with_defaults_without_contacting_server(self):
        self.assertEqual(self.app.selectbox(key="luggage_type").value, "Nahrbtnik")
        self.assertEqual(self.app.number_input(key="empty_weight_kg").value, 0.8)
        self.assertEqual(self.app.number_input(key="max_weight_kg").value, 5.0)
        self.assertEqual(self.app.session_state["current_items"], list(DEFAULT_ITEMS))
        self.assertEqual(self.app.data_editor[0].editing_mode, "dynamic")
        self.assertIn("Povezava še ni bila preverjena.", [item.value for item in self.app.caption])
        self.assertFalse(self.app.metric)
        self.client.assert_not_called()

    def test_presets_and_custom_weights_persist(self):
        self.app.selectbox(key="luggage_type").select("Veliki kovček").run()
        self.assertEqual(self.app.number_input(key="empty_weight_kg").value, 4.0)
        self.assertEqual(self.app.number_input(key="max_weight_kg").value, 23.0)
        self.app.number_input(key="empty_weight_kg").set_value(4.123).run()
        self.app.number_input(key="max_weight_kg").set_value(14.002).run()
        self.assertEqual(self.app.number_input(key="empty_weight_kg").value, 4.123)
        self.assertEqual(self.app.number_input(key="max_weight_kg").value, 14.002)
        self.client.assert_not_called()
        self.submit()
        self.assertEqual(
            self.client.call_args.args[0]["luggage"],
            {"type": "Veliki kovček", "empty_weight_g": 4123, "max_weight_g": 14002},
        )

    def test_item_edits_addition_and_removal_survive_preset_and_submit(self):
        changed = {"name": "Majica z rokavi", "category": "Poletna oblačila", "quantity": 4, "unit_weight_g": 210}
        added = {"name": "Dežnik", "category": "Dodatki", "quantity": 1, "unit_weight_g": 260}
        self.edit(edited={0: changed}, added=[added], deleted=[1])
        expected = [changed, *DEFAULT_ITEMS[2:], added]
        self.assertEqual(self.app.session_state["current_items"], expected)
        self.app.selectbox(key="luggage_type").select("Kabinski kovček").run()
        self.assertEqual(self.app.session_state["current_items"], expected)
        self.client.assert_not_called()
        self.submit()
        self.client.assert_called_once()
        self.assertEqual(self.client.call_args.args[0]["items"], expected)
        self.assertEqual(self.app.session_state["current_items"], expected)
        self.app.run()
        self.client.assert_called_once()

    def test_reset_keeps_preset_and_restores_table_and_weights(self):
        self.app.selectbox(key="luggage_type").select("Kabinski kovček").run()
        self.app.number_input(key="empty_weight_kg").set_value(1.8).run()
        self.app.number_input(key="max_weight_kg").set_value(7.0).run()
        self.edit(edited={0: {"quantity": 7}}, deleted=[1])
        self.app.button(key="reset_defaults").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.selectbox(key="luggage_type").value, "Kabinski kovček")
        self.assertEqual(self.app.number_input(key="empty_weight_kg").value, 2.5)
        self.assertEqual(self.app.number_input(key="max_weight_kg").value, 10.0)
        self.assertEqual(self.app.session_state["current_items"], list(DEFAULT_ITEMS))
        self.client.assert_not_called()

    def test_uses_server_results_for_metrics_progress_and_chart(self):
        self.submit()
        self.assertEqual(
            {metric.label: metric.value for metric in self.app.metric},
            {
                "Skupna teža predmetov": "2,51 kg",
                "Teža prazne prtljage": "2,5 kg",
                "Skupna teža prtljage": "5,01 kg",
                "Največja dovoljena teža": "10 kg",
                "Število enot predmetov": "4",
            },
        )
        self.assertIn("Strežnik je dosegljiv.", [item.value for item in self.app.caption])
        self.assertIn("4,99 kg", self.app.success[0].value)
        self.assertIn("Prenosnik", self.app.text[0].value)
        self.assertIn("Elektronika", self.app.text[1].value)
        self.assertEqual(self.app.get("progress")[0].proto.text, "Izkoristek dovoljene teže: 50,1 %")
        encoding = json.loads(self.app.get("vega_lite_chart")[0].proto.spec)["encoding"]
        self.assertEqual(encoding["x"]["field"], "Teža (kg)")
        self.assertEqual(encoding["y"]["field"], "Kategorija")

    def test_overweight_caps_only_visual_progress(self):
        self.client.return_value = {
            **ANALYSIS,
            "max_weight_g": 4000,
            "remaining_weight_g": 0,
            "overweight_g": 1010,
            "utilization_percent": 125.25,
            "is_overweight": True,
        }
        self.submit()
        self.assertIn("Prtljaga presega dovoljeno težo.", self.app.warning[0].value)
        self.assertIn("1,01 kg", self.app.warning[0].value)
        progress = self.app.get("progress")[0].proto
        self.assertEqual(progress.value, 100)
        self.assertEqual(progress.text, "Izkoristek dovoljene teže: 125,25 %")

    def test_empty_list_is_sent_and_shows_no_category_chart(self):
        self.edit(deleted=list(range(len(DEFAULT_ITEMS))))
        self.client.return_value = {
            **ANALYSIS,
            "total_items_quantity": 0,
            "items_weight_g": 0,
            "category_weights": [],
            "heaviest_item": None,
            "heaviest_category": None,
        }
        self.submit()
        self.assertEqual(self.client.call_args.args[0]["items"], [])
        self.assertFalse(self.app.get("vega_lite_chart"))

    def test_fractional_item_quantity_is_not_silently_rounded(self):
        self.edit(edited={0: {"quantity": 2.5}})
        self.submit()
        self.assertIn("celo število", self.app.error[0].value)
        self.assertEqual(self.app.session_state["current_items"][0]["quantity"], 2.5)
        self.client.assert_not_called()

    def test_input_change_invalidates_result_until_new_analysis(self):
        self.submit()
        self.app.number_input(key="max_weight_kg").set_value(6.0).run()
        self.assertFalse(self.app.metric)
        self.assertIn("znova analizirajte", self.app.info[0].value)
        self.app.number_input(key="max_weight_kg").set_value(5.0).run()
        self.assertFalse(self.app.metric)
        self.client.assert_called_once()
        self.submit()
        self.assertTrue(self.app.metric)

    def test_connection_and_waiting_status_then_timeout_message(self):
        def receive_timeout(request_data, *, on_waiting):
            on_waiting()
            raise pipe_client.PipeClientError("TIMEOUT", pipe_client.TIMEOUT_MESSAGE)

        self.client.side_effect = receive_timeout
        with patch.object(DeltaGenerator, "caption", autospec=True, side_effect=DeltaGenerator.caption) as caption:
            self.submit()
        statuses = [call.args[1] for call in caption.call_args_list]
        self.assertEqual(statuses[-3:], [
            "Povezovanje s strežnikom ...", "Čakanje na odgovor ...", "Strežnik ni dosegljiv.",
        ])
        self.assertEqual(self.app.error[0].value, pipe_client.TIMEOUT_MESSAGE)

    def test_server_failure_keeps_input_and_retry_replaces_stale_result(self):
        self.edit(edited={0: {"quantity": 9}})
        self.app.number_input(key="max_weight_kg").set_value(6.0).run()
        self.submit()
        self.client.side_effect = pipe_client.PipeClientError("UNAVAILABLE", pipe_client.UNAVAILABLE_MESSAGE)
        self.submit()
        self.assertFalse(self.app.metric)
        self.assertIn("znova analizirajte", self.app.info[0].value)
        self.assertEqual(self.app.error[0].value, pipe_client.UNAVAILABLE_MESSAGE)
        self.assertIn("Strežnik ni dosegljiv.", [item.value for item in self.app.caption])
        self.assertEqual(self.app.number_input(key="max_weight_kg").value, 6.0)
        self.assertEqual(self.app.session_state["current_items"][0]["quantity"], 9)
        self.client.side_effect = None
        self.submit()
        self.assertTrue(self.app.metric)
        self.assertFalse(self.app.error)
        self.assertEqual(self.client.call_args.args[0]["items"][0]["quantity"], 9)


if __name__ == "__main__":
    unittest.main()
