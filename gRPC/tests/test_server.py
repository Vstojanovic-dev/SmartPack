import unittest
from unittest.mock import patch

import grpc
import packing_pb2 as pb
from server import PackingService, create_server


class Aborted(Exception):
    def __init__(self, code):
        self.code = code


class Context:
    def abort(self, code, details):
        raise Aborted(code)


class ServerTests(unittest.TestCase):
    def test_packing_item_protobuf_round_trip_preserves_fields(self):
        original = pb.PackingItem(name='Čepička / USB charger', category='Wear / Electronics')
        encoded = original.SerializeToString()
        restored = pb.PackingItem.FromString(encoded)
        self.assertIsInstance(encoded, bytes)
        self.assertEqual(restored.name, 'Čepička / USB charger')
        self.assertEqual(restored.category, 'Wear / Electronics')

    def test_unexpected_loader_failure_returns_internal(self):
        # The I/O boundary alone is replaced; the actual error mapping runs.
        with patch('server.load_packing_data', side_effect=RuntimeError('unexpected')):
            with self.assertLogs(level='ERROR'):
                with self.assertRaises(Aborted) as caught:
                    PackingService().GetCategories(pb.EmptyRequest(), Context())
        self.assertEqual(caught.exception.code, grpc.StatusCode.INTERNAL)

    def test_invalid_demo_delays_are_rejected_before_binding(self):
        for delay in (-1, float('nan'), float('inf')):
            with self.subTest(delay=delay), self.assertRaises(ValueError):
                create_server('127.0.0.1:0', demo_delay=delay)


if __name__ == '__main__':
    unittest.main()
