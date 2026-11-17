"""Streamlit behavior with a real localhost gRPC server."""
import json
import os
from pathlib import Path
from concurrent import futures
import tempfile
import threading
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from streamlit.delta_generator import DeltaGenerator
import grpc
import packing_pb2 as pb
import packing_pb2_grpc as rpc
from server import PackingService, create_server

APP = Path(__file__).resolve().parents[1] / 'app.py'


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        source = Path(self.temp.name) / 'packing.json'
        source.write_text(json.dumps({'categories': [
            {'name': 'Travel', 'items': ['Passport', 'Phone charger']},
            {'name': 'Clothes', 'items': ['Walking shoes']},
        ]}), encoding='utf-8')
        self.source = source
        self.server, port = create_server('127.0.0.1:0', source)
        self.server.start()
        self.addCleanup(lambda: self.server.stop(0).wait(5))
        self.target = f'127.0.0.1:{port}'
        env = patch.dict(os.environ, {'SMARTPACK_GRPC_TARGET': self.target})
        env.start()
        self.addCleanup(env.stop)

    def app(self):
        app = AppTest.from_file(str(APP), default_timeout=15).run()
        self.assertFalse(app.exception)
        return app

    def test_categories_selection_and_no_automatic_stream(self):
        app = self.app()
        self.assertEqual(app.selectbox[0].options, ['Travel', 'Clothes'])
        self.assertIn('Passport', '\n'.join(x.value for x in app.markdown))
        self.assertEqual(app.session_state['stream_items'], [])
        app.selectbox[0].select('Clothes').run()
        self.assertIn('Walking shoes', '\n'.join(x.value for x in app.markdown))

    def test_stream_updates_ui_before_server_finishes(self):
        observed = threading.Event()
        original = DeltaGenerator.markdown

        class GatedService(PackingService):
            def StreamPackingItems(service, request, context):
                yield pb.PackingItem(name='Passport', category='Travel')
                if not observed.wait(5):
                    context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, 'UI did not update')
                yield pb.PackingItem(name='Phone charger', category='Travel')

        def record_markdown(element, body, *args, **kwargs):
            result = original(element, body, *args, **kwargs)
            if body == 'Prejeti predmeti: 1':
                observed.set()
            return result

        service = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
        rpc.add_PackingServiceServicer_to_server(GatedService(self.source), service)
        port = service.add_insecure_port('127.0.0.1:0')
        service.start()
        self.addCleanup(lambda: service.stop(0).wait(5))
        with patch.dict(os.environ, {'SMARTPACK_GRPC_TARGET': f'127.0.0.1:{port}'}):
            app = self.app()
            app.multiselect[0].set_value(['Travel']).run()
            with patch.object(DeltaGenerator, 'markdown', record_markdown):
                app.button(key='stream').click().run()
        self.assertTrue(observed.is_set())
        self.assertIn('Pretakanje zaključeno.', [x.value for x in app.success])
        self.assertEqual(len(app.session_state['stream_items']), 2)

    def test_stream_iteration_error_retains_partial_results(self):
        class FailingService(PackingService):
            def StreamPackingItems(service, request, context):
                yield pb.PackingItem(name='Passport', category='Travel')
                context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, 'Test deadline')

        service = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
        rpc.add_PackingServiceServicer_to_server(FailingService(self.source), service)
        port = service.add_insecure_port('127.0.0.1:0')
        service.start()
        self.addCleanup(lambda: service.stop(0).wait(5))
        with patch.dict(os.environ, {'SMARTPACK_GRPC_TARGET': f'127.0.0.1:{port}'}):
            app = self.app()
            app.multiselect[0].set_value(['Travel']).run()
            app.button(key='stream').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['stream_items'], [('Passport', 'Travel')])
        self.assertFalse(app.session_state['stream_complete'])
        self.assertIn('Časovna omejitev zahteve je potekla. Poskusite znova.',
                      [x.value for x in app.error])

    def test_search_results_no_results_and_empty_validation(self):
        app = self.app()
        app.text_input[0].input(' CHARGER ').run()
        app.button(key='search').click().run()
        self.assertEqual(app.session_state['search_items'], [('Phone charger', 'Travel')])
        app.selectbox[0].select('Clothes').run()
        self.assertEqual(app.session_state['search_items'], [('Phone charger', 'Travel')])
        app.text_input[0].input('xyzzy').run()
        app.button(key='search').click().run()
        self.assertIn('Ni najdenih predmetov.', [x.value for x in app.info])
        app.text_input[0].input('   ').run()
        app.button(key='search').click().run()
        self.assertIn('Vnesite besedilo za iskanje.', [x.value for x in app.warning])

    def test_repeated_stream_counter_and_retention(self):
        app = self.app()
        app.button(key='stream').click().run()
        self.assertIn('Izberite vsaj eno kategorijo.', [x.value for x in app.warning])
        app.multiselect[0].set_value(['Travel', 'Clothes']).run()
        for _ in range(2):
            app.button(key='stream').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.session_state['stream_items']), 3)
            self.assertIn('Prejeti predmeti: 3', [x.value for x in app.markdown])
            self.assertIn('Pretakanje zaključeno.', [x.value for x in app.success])
        app.text_input[0].input('anything').run()
        self.assertEqual(len(app.session_state['stream_items']), 3)
        self.assertIn('Prejeti predmeti: 3', [x.value for x in app.markdown])

    def test_unavailable_server_and_retry(self):
        self.server.stop(0).wait(5)
        app = self.app()
        self.assertIn('Povezava s strežnikom ni na voljo. Najprej zaženite gRPC strežnik.',
                      [x.value for x in app.error])
        self.server, _ = create_server(self.target, self.source)
        self.server.start()
        app.button(key='retry').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[0].options, ['Travel', 'Clothes'])

    def test_disconnect_reconnect_preserves_user_choices(self):
        app = self.app()
        app.selectbox[0].select('Clothes').run()
        app.text_input[0].input('charger').run()
        app.multiselect[0].set_value(['Travel', 'Clothes']).run()
        self.server.stop(0).wait(5)
        app.button(key='retry').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.selectbox), 1)
        self.assertEqual(app.selectbox[0].value, 'Clothes')
        self.server, _ = create_server(self.target, self.source)
        self.server.start()
        app.button(key='retry').click().run()
        self.assertEqual(app.selectbox[0].value, 'Clothes')
        self.assertEqual(app.text_input[0].value, 'charger')
        self.assertEqual(app.multiselect[0].value, ['Travel', 'Clothes'])


if __name__ == '__main__':
    unittest.main()
