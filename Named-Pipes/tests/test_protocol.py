import io
import unittest

from pipe_protocol import (
    ACTION,
    CHUNK_BYTES,
    HEADER,
    MAX_MESSAGE_BYTES,
    MessageSizeError,
    ProtocolError,
    decode_payload,
    encode_frame,
    error_response,
    read_frame,
    success_response,
    validate_response,
)
from pipe_server import handle_request

EMPTY_RESULTS = {
    "total_items_quantity": 0,
    "items_weight_g": 0,
    "empty_luggage_weight_g": 800,
    "total_weight_g": 800,
    "max_weight_g": 5000,
    "remaining_weight_g": 4200,
    "overweight_g": 0,
    "utilization_percent": 16.0,
    "is_overweight": False,
    "category_weights": [],
    "heaviest_item": None,
    "heaviest_category": None,
}


class JsonProtocolTests(unittest.TestCase):
    def test_utf8_request_serialization_and_deserialization(self):
        request = {
            "request_id": "test-1",
            "action": ACTION,
            "luggage": {"type": "Kabinski kovček", "empty_weight_g": 2500, "max_weight_g": 10000},
            "items": [{"name": "Zobna ščetka", "category": "Higiena", "quantity": 1, "unit_weight_g": 20}],
        }
        frame = encode_frame(request)
        self.assertEqual(HEADER.unpack_from(frame)[0], len(frame) - HEADER.size)
        self.assertIn("Zobna ščetka".encode(), frame)
        self.assertEqual(read_frame(io.BytesIO(frame).read), request)

    def test_success_response_serialization_and_deserialization(self):
        result = success_response("id", EMPTY_RESULTS)
        received = read_frame(io.BytesIO(encode_frame(result)).read)
        self.assertEqual(validate_response(received, "id"), result)

    def test_non_json_payloads_and_nonfinite_numbers(self):
        for bad_json in (b'{"items":', b"\xff", b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(bad_json=bad_json), self.assertRaises(ProtocolError):
                decode_payload(bad_json)
        with self.assertRaises(ProtocolError):
            encode_frame({"weight": float("nan")})

    def test_malformed_request_structure_and_request_ids(self):
        for request in ([], {}, {"request_id": 42}, {"request_id": "\ud800"}):
            with self.subTest(request=request):
                response = handle_request(request)
                self.assertIsNone(response["request_id"])
                self.assertEqual(response["error"]["code"], "INVALID_INPUT")

    def test_unknown_action(self):
        response = handle_request({"request_id": "id", "action": "list_luggage"})
        self.assertEqual(validate_response(response, "id")["error"]["code"], "UNKNOWN_ACTION")

    def test_mismatched_response_id(self):
        with self.assertRaises(ProtocolError):
            validate_response(success_response("other-id", EMPTY_RESULTS), "id")

    def test_oversized_message_fails_before_payload_read(self):
        with self.assertRaises(MessageSizeError):
            encode_frame({"data": "a" * MAX_MESSAGE_BYTES})
        for size in (0, MAX_MESSAGE_BYTES + 1):
            with self.subTest(size=size):
                stream = io.BytesIO(HEADER.pack(size) + b"payload")
                with self.assertRaises(MessageSizeError):
                    read_frame(stream.read)
                self.assertEqual(stream.tell(), HEADER.size)

    def test_message_read_in_multiple_chunks(self):
        request = {"items": ["Čevlji za potovanje"] * 500}
        frame = encode_frame(request)
        self.assertGreater(len(frame), 2 * CHUNK_BYTES)
        stream = io.BytesIO(frame)

        def short_read(size):
            self.assertLessEqual(size, CHUNK_BYTES)
            return stream.read(min(127, size))

        self.assertEqual(read_frame(short_read), request)

    def test_truncated_frame(self):
        complete = encode_frame({"id": 1})
        for partial in (complete[:2], complete[:-1]):
            with self.subTest(partial=partial), self.assertRaises(EOFError):
                read_frame(io.BytesIO(partial).read)

    def test_structured_error_response(self):
        response = error_response("id", "INVALID_INPUT", "Vnesite težo predmeta.")
        received = read_frame(io.BytesIO(encode_frame(response)).read)
        self.assertEqual(validate_response(received, "id"), response)

    def test_incomplete_or_incorrect_success_response(self):
        for field in EMPTY_RESULTS:
            with self.subTest(field=field), self.assertRaises(ProtocolError):
                result = {name: value for name, value in EMPTY_RESULTS.items() if name != field}
                validate_response(success_response("id", result), "id")
        for fields in (
            {"is_overweight": 1},
            {"utilization_percent": float("inf")},
            {"total_weight_g": True},
            {"max_weight_g": 0},
            {"total_items_quantity": 1},
            {"category_weights": [{"category": "A", "weight_g": "2"}]},
        ):
            with self.subTest(fields=fields), self.assertRaises(ProtocolError):
                validate_response(success_response("id", EMPTY_RESULTS | fields), "id")


if __name__ == "__main__":
    unittest.main()
