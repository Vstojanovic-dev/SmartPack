import copy
import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
import time
import unittest
import uuid

import pipe_client
from pipe_client import PipeClientError, analyze_luggage
from pipe_protocol import CHUNK_BYTES, HEADER, MAX_MESSAGE_BYTES, PIPE_NAME, encode_frame, read_frame

ROOT = Path(__file__).resolve().parents[1]
REQUEST = {
    "luggage": {"type": "Kabinski kovček", "empty_weight_g": 2500, "max_weight_g": 10000},
    "items": [
        {"name": "Majica", "category": "Oblačila", "quantity": 2, "unit_weight_g": 180},
        {"name": "Kavbojke", "category": "Oblačila", "quantity": 1, "unit_weight_g": 650},
        {"name": "Prenosnik", "category": "Elektronika", "quantity": 1, "unit_weight_g": 1500},
    ],
}
EXPECTED = {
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

if pipe_client.pipe_transport is not None:
    import pipe_transport
    import pywintypes
    import win32event
    import win32pipe
    import winerror


@unittest.skipUnless(pipe_client.pipe_transport is not None, "Zahteva Windows in pywin32.")
class WindowsPipeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.pipe_name = f"{PIPE_NAME}_{uuid.uuid4().hex}"

    def _stop(self, process):
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)

    def _start(self, path, *args):
        process = subprocess.Popen(
            [sys.executable, str(path), *args],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(self._stop, process)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if process.poll() is not None:
                self.fail(f"Strežnik se je predčasno ustavil, izhodna koda {process.returncode}.")
            try:
                win32pipe.WaitNamedPipe(self.pipe_name, 20)
                return process
            except pywintypes.error as error:
                if error.winerror not in (winerror.ERROR_FILE_NOT_FOUND, winerror.ERROR_SEM_TIMEOUT):
                    raise
                time.sleep(0.01)
        self.fail("Poimenovana cev ni pripravljena v petih sekundah.")

    def _server(self):
        return self._start(ROOT / "pipe_server.py", "--pipe-name", self.pipe_name)

    def _delayed_peer(self, delay, mode="respond"):
        event_name = rf"Local\smartpack_test_{uuid.uuid4().hex}"
        signal = win32event.CreateEvent(None, True, False, event_name)
        self.addCleanup(signal.Close)
        process = self._start(Path(__file__).with_name("delayed_pipe_peer.py"), self.pipe_name,
                              event_name, str(delay), mode)
        return process, signal

    def _analyze(self, request=REQUEST, **kwargs):
        return analyze_luggage(request, pipe_name=self.pipe_name, **kwargs)

    def _assert_expected(self, result):
        weights = sorted(result["category_weights"], key=lambda entry: entry["category"])
        expected_weights = sorted(EXPECTED["category_weights"], key=lambda entry: entry["category"])
        self.assertEqual(result | {"category_weights": weights}, EXPECTED | {"category_weights": expected_weights})

    def test_known_results_over_real_pipe_in_separate_process(self):
        process = self._server()
        self.assertNotEqual(process.pid, os.getpid())
        self.assertIsNone(process.poll())
        self._assert_expected(self._analyze())

    def test_three_sequential_requests_on_one_server(self):
        process = self._server()
        self._assert_expected(self._analyze())

        overweight = copy.deepcopy(REQUEST)
        overweight["luggage"]["max_weight_g"] = 4000
        result = self._analyze(overweight)
        self.assertEqual(result["total_weight_g"], 5010)
        self.assertEqual(result["overweight_g"], 1010)
        self.assertEqual(result["remaining_weight_g"], 0)
        self.assertEqual(result["utilization_percent"], 125.25)
        self.assertIs(result["is_overweight"], True)

        result = self._analyze(REQUEST | {"items": []})
        self.assertEqual(result["total_weight_g"], 2500)
        self.assertEqual(result["total_items_quantity"], 0)
        self.assertEqual(result["category_weights"], [])
        self.assertIsNone(result["heaviest_item"])
        self.assertIsNone(result["heaviest_category"])
        self.assertIsNone(process.poll())

    def test_server_not_running(self):
        started = time.monotonic()
        with self.assertRaises(PipeClientError) as failure:
            self._analyze(timeout_seconds=0.15)
        self.assertEqual(failure.exception.code, "UNAVAILABLE")
        self.assertLess(time.monotonic() - started, 1.0)

    def test_reconnect_after_server_starts(self):
        with self.assertRaises(PipeClientError) as failure:
            self._analyze(timeout_seconds=0.1)
        self.assertEqual(failure.exception.code, "UNAVAILABLE")
        self._server()
        self._assert_expected(self._analyze())

    def test_response_timeout_after_peer_received_request_and_reconnect(self):
        process, received = self._delayed_peer(0.8)
        started = time.monotonic()
        with self.assertRaises(PipeClientError) as failure:
            self._analyze(timeout_seconds=0.3)
        self.assertEqual(failure.exception.code, "TIMEOUT")
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(win32event.WaitForSingleObject(received, 0), win32event.WAIT_OBJECT_0)
        self.assertEqual(process.wait(timeout=4), 0)
        self._server()
        self._assert_expected(self._analyze())

    def test_server_terminated_during_response_wait(self):
        process, received = self._delayed_peer(30)
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = executor.submit(self._analyze, timeout_seconds=5)
            try:
                self.assertEqual(win32event.WaitForSingleObject(received, 2500), win32event.WAIT_OBJECT_0)
            finally:
                self._stop(process)
            with self.assertRaises(PipeClientError) as failure:
                response.result(timeout=2)
        self.assertEqual(failure.exception.code, "DISCONNECTED")

    def test_reject_invalid_input_and_keep_serving(self):
        self._server()
        invalid = copy.deepcopy(REQUEST)
        invalid["items"][0]["quantity"] = -2
        with self.assertRaises(PipeClientError) as failure:
            self._analyze(invalid)
        self.assertEqual(failure.exception.code, "INVALID_INPUT")
        self.assertTrue(str(failure.exception))
        self._assert_expected(self._analyze())

    def test_request_and_response_larger_than_io_chunk(self):
        request = REQUEST | {
            "items": [
                {"name": f"Potovalni predmet {row}", "category": f"Kategorija št. {row}",
                 "quantity": 2, "unit_weight_g": row}
                for row in range(1, 181)
            ]
        }
        self.assertGreater(len(encode_frame(request)), CHUNK_BYTES)
        self._server()
        result = self._analyze(request)
        self.assertGreater(len(encode_frame(result)), CHUNK_BYTES)
        self.assertEqual(result["total_items_quantity"], 360)
        self.assertEqual(result["items_weight_g"], 32580)
        self.assertEqual({entry["category"]: entry["weight_g"] for entry in result["category_weights"]},
                         {f"Kategorija št. {row}": row * 2 for row in range(1, 181)})
        self.assertEqual(result["heaviest_item"]["name"], "Potovalni predmet 180")

    def test_malformed_and_oversized_frames_do_not_stop_server(self):
        self._server()
        frames = ((HEADER.pack(1) + b"{", "INVALID_JSON"),
                  (HEADER.pack(MAX_MESSAGE_BYTES + 1), "MESSAGE_TOO_LARGE"))
        for frame, error_code in frames:
            with self.subTest(error_code=error_code):
                deadline = time.monotonic() + 2
                handle = pipe_transport.open_pipe(self.pipe_name, deadline)
                try:
                    pipe_transport.write(handle, frame, deadline)
                    response = read_frame(lambda size: pipe_transport.read(handle, size, deadline))
                finally:
                    handle.Close()
                self.assertIsNone(response["request_id"])
                self.assertIs(response["success"], False)
                self.assertEqual(response["error"]["code"], error_code)
        self._assert_expected(self._analyze())

    def test_pending_write_timeout_against_peer_that_never_reads(self):
        process, accepted = self._delayed_peer(30, "stall")
        request = REQUEST | {"items": [{"name": "x" * 100, "category": "A", "quantity": 1,
                                         "unit_weight_g": 1}] * 250}
        phases = []
        started = time.monotonic()
        with self.assertRaises(PipeClientError) as failure:
            self._analyze(request, timeout_seconds=0.3, on_waiting=lambda: phases.append("waiting"))
        self.assertEqual(failure.exception.code, "TIMEOUT")
        self.assertEqual(phases, [])
        self.assertEqual(win32event.WaitForSingleObject(accepted, 0), win32event.WAIT_OBJECT_0)
        self.assertLess(time.monotonic() - started, 1.0)
        self._stop(process)


if __name__ == "__main__":
    unittest.main()
