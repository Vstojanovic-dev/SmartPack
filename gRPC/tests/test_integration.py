from concurrent import futures
import json
from pathlib import Path
import tempfile
import threading
import unittest

import grpc
import packing_pb2 as pb
import packing_pb2_grpc as rpc
import server as server_module
from client import PackingClient


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.server_module = server_module
        self.Client = PackingClient
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'packing.json'
        self.write([{'name': 'Documents', 'items': ['Passport', 'Passport', '']}, {'name': 'Electronics', 'items': ['Phone charger', 'Camera', 'Passport']}])
        self.server, port = self.server_module.create_server('127.0.0.1:0', self.path)
        self.server.start()
        self.addCleanup(lambda: self.server.stop(0).wait(5))
        self.client = self.Client(f'127.0.0.1:{port}')
        self.addCleanup(self.client.close)

    def write(self, categories):
        self.path.write_text(json.dumps({'categories': categories}), encoding='utf-8')

    def assert_status(self, code, operation):
        with self.assertRaises(grpc.RpcError) as caught:
            operation()
        self.assertEqual(caught.exception.code(), code)

    def test_all_four_rpcs_over_localhost(self):
        self.assertEqual(list(self.client.get_categories().categories), ['Documents', 'Electronics'])
        items = self.client.get_items_by_category(' Documents ').items
        self.assertEqual([(i.name, i.category) for i in items], [('Passport', 'Documents')])
        for query in (' CHARGER ', 'charger', 'charg'):
            self.assertEqual([(i.name, i.category) for i in self.client.search_items(query).items], [('Phone charger', 'Electronics')])
        self.assertEqual(list(self.client.search_items('not present').items), [])
        self.assertEqual(len(self.client.search_items('passport').items), 2)
        stream = self.client.stream_packing_items(['Electronics', 'Electronics', 'Documents'])
        self.assertIs(iter(stream), stream)
        items = list(stream)
        self.assertTrue(all(isinstance(item, pb.PackingItem) for item in items))
        self.assertEqual([(i.name, i.category) for i in items], [('Phone charger', 'Electronics'), ('Camera', 'Electronics'), ('Passport', 'Electronics'), ('Passport', 'Documents')])

    def test_invalid_requests_and_unknown_categories(self):
        for operation in (lambda: self.client.get_items_by_category(' '), lambda: self.client.search_items(' '), lambda: list(self.client.stream_packing_items([])), lambda: list(self.client.stream_packing_items(['Documents', ' ']))):
            self.assert_status(grpc.StatusCode.INVALID_ARGUMENT, operation)
        for operation in (lambda: self.client.get_items_by_category('Unknown'), lambda: list(self.client.stream_packing_items(['Documents', 'Unknown']))):
            self.assert_status(grpc.StatusCode.NOT_FOUND, operation)

    def test_data_reload_and_source_errors(self):
        self.write([{'name': 'Updated', 'items': ['New item']}])
        self.assertEqual(list(self.client.get_categories().categories), ['Updated'])
        for raw in ('{bad', '{}', '{"categories": []}'):
            self.path.write_text(raw, encoding='utf-8')
            self.assert_status(grpc.StatusCode.FAILED_PRECONDITION, self.client.get_categories)
        self.path.unlink()
        self.assert_status(grpc.StatusCode.FAILED_PRECONDITION, self.client.get_categories)

    def test_context_manager_and_unavailable_server(self):
        server, port = self.server_module.create_server('127.0.0.1:0', self.path)
        server.start()
        with self.Client(f'127.0.0.1:{port}') as client:
            self.assertEqual(len(client.get_categories().categories), 2)
        server.stop(0).wait(5)
        with self.Client(f'127.0.0.1:{port}') as client:
            self.assert_status(grpc.StatusCode.UNAVAILABLE, client.get_categories)

    def test_first_message_arrives_before_server_finishes(self):
        release = threading.Event()
        paused = threading.Event()
        finished = threading.Event()
        base = self.server_module.PackingService

        class GatedService(base):
            def StreamPackingItems(inner, request, context):
                try:
                    source = super().StreamPackingItems(request, context)
                    yield next(source)
                    paused.set()
                    if not release.wait(5):
                        context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, 'test gate expired')
                    yield from source
                finally:
                    finished.set()

        server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
        rpc.add_PackingServiceServicer_to_server(GatedService(self.path), server)
        port = server.add_insecure_port('127.0.0.1:0')
        server.start()
        self.addCleanup(lambda: server.stop(0).wait(5))
        self.addCleanup(release.set)
        with self.Client(f'127.0.0.1:{port}') as client:
            stream = client.stream_packing_items(['Electronics'])
            self.assertEqual(next(stream).name, 'Phone charger')
            self.assertTrue(paused.wait(2))
            self.assertFalse(finished.is_set(), 'first message must arrive while server is blocked')
            release.set()
            self.assertEqual([i.name for i in stream], ['Camera', 'Passport'])
            self.assertTrue(finished.wait(2))

    def test_cancellation_releases_server_worker_during_demo_delay(self):
        finished = threading.Event()
        base = self.server_module.PackingService

        class ObservedService(base):
            def StreamPackingItems(inner, request, context):
                try:
                    yield from super().StreamPackingItems(request, context)
                finally:
                    finished.set()

        server = grpc.server(futures.ThreadPoolExecutor(max_workers=1))
        rpc.add_PackingServiceServicer_to_server(ObservedService(self.path, demo_delay=10), server)
        port = server.add_insecure_port('127.0.0.1:0')
        server.start()
        self.addCleanup(lambda: server.stop(0).wait(5))
        with self.Client(f'127.0.0.1:{port}') as client:
            stream = client.stream_packing_items(['Electronics'])
            self.assertEqual(next(stream).name, 'Phone charger')
            self.assertTrue(stream.cancel())
            self.assertTrue(finished.wait(2), 'cancellation must interrupt the 10 second delay')
            self.assert_status(grpc.StatusCode.CANCELLED, lambda: next(stream))
            self.assertEqual(len(client.get_categories().categories), 2)


if __name__ == '__main__':
    unittest.main()
