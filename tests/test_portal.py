import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

class PortalServicesTests(unittest.TestCase):
    def services(self):
        path = ROOT / 'portal' / 'services.py'
        self.assertTrue(path.exists(), 'Portal service integration is missing')
        spec = importlib.util.spec_from_file_location('portal_services_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_xml_filters_and_both_exports_use_same_records(self):
        svc = self.services()
        xml = svc.local_module('XML-JSON', 'main')
        records = xml.nalozi_podatke()
        destination = records[0]['destinacija']['naziv']
        selected = xml.filtriraj_potovanja(records, destinacija=destination)
        exports = svc.trip_exports(selected)
        self.assertEqual(json.loads(exports['json'])['potovanja'], selected)
        import xml.etree.ElementTree as ET
        self.assertEqual([e.get('id') for e in ET.fromstring(exports['xml'])], [r['id'] for r in selected])

    def test_parser_failure_preserves_old_file_and_success_uses_existing_save(self):
        svc = self.services()
        parser = svc.local_module('Parser', 'parser')
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'packing.json'
            output.write_text('original', encoding='utf-8')
            with patch.object(parser, 'OUTPUT_FILE', output), patch.object(parser, 'download_html', side_effect=parser.ParserError('offline')):
                with self.assertRaises(parser.ParserError):
                    svc.refresh_parser('operator@example.org')
                self.assertEqual(output.read_text(), 'original')
            html = '<div id="mw-content-text" class="mw-parser-output"><h2>Documents</h2><ul><li>Passport</li></ul></div>'
            with patch.object(parser, 'OUTPUT_FILE', output), patch.object(parser, 'download_html', return_value=html):
                svc.refresh_parser('operator@example.org')
            self.assertEqual(json.loads(output.read_text())['categories'][0]['items'], ['Passport'])

    def test_contact_validation_rejects_before_network(self):
        svc = self.services()
        parser = svc.local_module('Parser', 'parser')
        with patch.object(parser, 'download_html') as download:
            with self.assertRaises(parser.ParserError):
                svc.refresh_parser('')
            download.assert_not_called()


class PortalUITests(unittest.TestCase):
    def app(self):
        from streamlit.testing.v1 import AppTest
        self.assertTrue((ROOT / 'app.py').exists(), 'Common portal is missing')
        return AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20)

    def test_home_and_xml_navigation_and_filter(self):
        at = self.app().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get('page_link')), 5)
        at.switch_page('portal/xml.py').run()
        self.assertFalse(at.exception)
        at.selectbox(key='xml_destination').select('Barcelona').run()
        self.assertEqual(at.metric[0].value, '2')
        self.assertEqual(len(at.get('download_button')), 2)

    def test_parser_preview_does_not_download(self):
        from portal.services import local_module
        parser = local_module('Parser', 'parser')
        with patch.object(parser, 'download_html', side_effect=AssertionError('eager network')):
            at = self.app().run().switch_page('portal/parser_page.py').run()
        self.assertFalse(at.exception)
        self.assertTrue(at.button)

    def test_existing_ai_accepts_input_and_reports_missing_credentials(self):
        with patch.dict('os.environ', {'GEMINI_API_KEY': '', 'GEOAPIFY_API_KEY': ''}):
            at = self.app().run().switch_page('portal/ai.py').run()
            self.assertFalse(at.exception)
            at.text_input[0].input('Barcelona, Spain')
            at.button[0].click().run()
            self.assertTrue(any('oba ključa' in e.value for e in at.error))


class LegacyIntegrationTests(unittest.TestCase):
    app = PortalUITests.app
    def test_ai_reads_existing_module_secrets_without_environment(self):
        import io
        import os
        import streamlit as st
        clean_env = {key: value for key, value in os.environ.items() if key not in {'GEMINI_API_KEY', 'GEOAPIFY_API_KEY', 'GEMINI_MODEL'}}
        original_open = Path.open
        module_secrets = ROOT / 'LLM' / '.streamlit' / 'secrets.toml'
        def isolated_open(path, *args, **kwargs):
            if path == module_secrets:
                return io.BytesIO(b'GEMINI_API_KEY="test-gemini"\nGEOAPIFY_API_KEY="test-geo"\n')
            return original_open(path, *args, **kwargs)
        # No ignored credential file or preexisting root secrets can satisfy this test.
        with patch.dict('os.environ', clean_env, clear=True), patch.object(st, 'secrets', {}), patch.object(Path, 'open', isolated_open):
            at = self.app().run().switch_page('portal/ai.py').run()
        self.assertFalse(at.exception)
        self.assertFalse(any('Nastavite GEMINI_API_KEY' in info.value for info in at.info))

    def test_open_data_real_ui_with_deterministic_rows_and_outage(self):
        from portal.services import local_module
        import pandas as pd
        from datetime import date
        import streamlit as st
        loader = local_module('Open-Data', 'data_loader')
        rows = pd.DataFrame([{'godina': date.today().year, 'mesec': month, 'obcina': town, 'prihodi': count} for month in (1, 2) for town, count in [('Ljubljana', 20), ('Bled', 10)]])
        st.cache_data.clear()
        with patch.object(loader, 'download_data', return_value=rows):
            at = self.app().run().switch_page('portal/open_data.py').run()
            self.assertFalse(at.exception)
            at.toggle[1].set_value(True).run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.selectbox), 4)
        st.cache_data.clear()
        with patch.object(loader, 'download_data', side_effect=RuntimeError('offline')):
            at = self.app().run().switch_page('portal/open_data.py').run()
            self.assertFalse(at.exception)
            self.assertTrue(any('offline' in error.value for error in at.error))
        st.cache_data.clear()

    def test_grpc_page_uses_real_ephemeral_transport_and_keeps_imports_isolated(self):
        from portal.services import local_module
        import sys
        sentinel = object()
        before = sys.modules.get('client', sentinel)
        server_module = local_module('gRPC', 'server')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'packing.json'
            path.write_text(json.dumps({'categories': [{'name': 'Documents', 'items': ['Passport', 'Visa']}, {'name': 'Clothing', 'items': ['Hat']}]}))
            server, port = server_module.create_server('127.0.0.1:0', path)
            server.start()
            try:
                with patch.dict('os.environ', {'SMARTPACK_GRPC_TARGET': f'127.0.0.1:{port}'}):
                    at = self.app().run().switch_page('portal/grpc_page.py').run()
                    self.assertFalse(at.exception)
                    at.text_input[0].input('pass')
                    at.button(key='search').click().run()
                    self.assertEqual(at.session_state['search_items'], [('Passport', 'Documents')])
                    at.multiselect[0].select('Documents')
                    at.button(key='stream').click().run()
                    self.assertEqual(at.session_state['stream_items'], [('Passport', 'Documents'), ('Visa', 'Documents')])
                    self.assertTrue(at.session_state['stream_complete'])
            finally:
                server.stop(0).wait()
        self.assertIs(sys.modules.get('client', sentinel), before)


class PackingWorkflowTests(unittest.TestCase):
    app = PortalUITests.app
    def test_real_form_context_and_checklist_survive_navigation(self):
        from LLM.models import Location, PackingRecommendation, ServiceError
        from LLM import geocoding_service, weather_service, context_service, llm_service
        location = Location(name='Barcelona', formatted='Barcelona, Spain', country='Spain', latitude=41.4, longitude=2.2)
        recommendation = PackingRecommendation(destination='Barcelona', duration_days=7, luggage_type='Nahrbtnik', categories=[{'name': 'Dokumenti', 'items': [{'name': 'Potni list', 'quantity': 1, 'unit': 'kos', 'reason': 'Identifikacija'}]}])
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test', 'GEOAPIFY_API_KEY': 'test'}), patch.object(geocoding_service, 'geocode_destination', return_value=location), patch.object(weather_service, 'get_weather_forecast', side_effect=ServiceError('offline')), patch.object(context_service, 'load_packing_data', side_effect=ServiceError('missing')), patch.object(llm_service, 'generate_packing_recommendation', return_value=recommendation):
            at = self.app().run().switch_page('portal/ai.py').run()
            at.text_input[0].input('Barcelona, Spain')
            at.button[0].click().run()
            self.assertFalse(at.exception)
            self.assertTrue(any('Vremenske napovedi' in warning.value for warning in at.warning))
            at.checkbox(key='packed_1_0_0').check().run()
            self.assertIn('Spakirano: 1 / 1', [element.value for element in at.markdown])
            at.switch_page('portal/xml.py').run()
            at.switch_page('portal/ai.py').run()
            self.assertTrue(at.checkbox(key='packed_1_0_0').value)
            self.assertTrue(at.get('download_button'))


class ParserUITests(unittest.TestCase):
    app = PortalUITests.app

    def test_explicit_refresh_reports_failure_then_displays_saved_success(self):
        from portal.services import local_module
        parser = local_module('Parser', 'parser')
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'packing.json'
            output.write_text(json.dumps({'categories': [{'name': 'Old', 'items': ['Old item']}]}))
            with patch.object(parser, 'OUTPUT_FILE', output):
                at = self.app().run().switch_page('portal/parser_page.py').run()
                at.text_input[0].input('operator@example.org')
                with patch.object(parser, 'download_html', side_effect=parser.ParserError('offline')):
                    at.button[0].click().run()
                self.assertTrue(any('offline' in e.value for e in at.error))
                self.assertEqual(json.loads(output.read_text())['categories'][0]['name'], 'Old')
                html = '<div id="mw-content-text"><h2>Documents</h2><ul><li>Passport</li></ul></div>'
                with patch.object(parser, 'download_html', return_value=html):
                    at.button[0].click().run()
                self.assertFalse(at.exception)
                self.assertTrue(at.success)
                self.assertEqual(json.loads(output.read_text())['categories'][0]['name'], 'Documents')
                self.assertTrue(any('Passport' in m.value for m in at.markdown))

class ImportIsolationTests(unittest.TestCase):
    app = PortalUITests.app

    def test_repeated_ai_navigation_does_not_accumulate_import_paths(self):
        import sys
        root_path = str(ROOT)
        before = sys.path.count(root_path)
        with patch.dict('os.environ', {'GEMINI_API_KEY': '', 'GEOAPIFY_API_KEY': ''}):
            at = self.app().run().switch_page('portal/ai.py').run()
            at.switch_page('portal/xml.py').run().switch_page('portal/ai.py').run()
        self.assertEqual(sys.path.count(root_path), max(1, before))

class PythonCompatibilityTests(unittest.TestCase):
    def test_python310_uses_tomli_when_stdlib_tomllib_absent(self):
        import builtins
        try:
            import tomllib
        except ModuleNotFoundError:
            import tomli as tomllib
        source = (ROOT / 'LLM' / 'app.py').read_text(encoding='utf-8')
        imports = source.split('from importlib.util', 1)[0]
        original_import = builtins.__import__
        def python310_import(name, *args, **kwargs):
            if name == 'tomllib':
                raise ModuleNotFoundError("No module named 'tomllib'", name='tomllib')
            if name == 'tomli':
                return tomllib
            return original_import(name, *args, **kwargs)
        namespace = {'__builtins__': dict(vars(builtins), __import__=python310_import)}
        exec(compile(imports, str(ROOT / 'LLM' / 'app.py'), 'exec'), namespace)
        self.assertIs(namespace['tomllib'], tomllib)


if __name__ == '__main__':
    unittest.main()
