import io
import time
import unittest
from unittest.mock import MagicMock, patch

import pipe_client
from pipe_client import PipeClientError, analyze_luggage
from pipe_protocol import ACTION, encode_frame, error_response, read_frame, success_response
from test_protocol import EMPTY_RESULTS

REQUEST = {
    "luggage": {"type": "Nahrbtnik", "empty_weight_g": 800, "max_weight_g": 5000},
    "items": [],
}


@unittest.skipUnless(pipe_client.pipe_transport is not None, "Zahteva Windows in pywin32.")
class PipeClientTests(unittest.TestCase):
    def setUp(self):
        self.handle = MagicMock()

    def _exchange(self, responder):
        stream = io.BytesIO()

        def receive_request(handle, frame, deadline):
            self.assertIs(handle, self.handle)
            request = read_frame(io.BytesIO(frame).read)
            self.assertEqual(request["action"], ACTION)
            self.assertEqual(request["luggage"], REQUEST["luggage"])
            self.assertEqual(request["items"], REQUEST["items"])
            stream.write(responder(request["request_id"]))
            stream.seek(0)

        def send_response(handle, size, deadline):
            self.assertIs(handle, self.handle)
            return stream.read(size)

        return receive_request, send_response

    def test_success_uses_one_deadline_and_closes_handle(self):
        receive, send = self._exchange(lambda request_id: encode_frame(success_response(request_id, EMPTY_RESULTS)))
        on_waiting = MagicMock()
        with patch.multiple(
            pipe_client.pipe_transport,
            open_pipe=MagicMock(return_value=self.handle),
            write=MagicMock(side_effect=receive),
            read=MagicMock(side_effect=send),
        ):
            result = analyze_luggage(REQUEST, on_waiting=on_waiting)
            _, deadline = pipe_client.pipe_transport.open_pipe.call_args.args
            self.assertEqual(pipe_client.pipe_transport.write.call_args.args[-1], deadline)
            for read_call in pipe_client.pipe_transport.read.call_args_list:
                self.assertEqual(read_call.args[-1], deadline)
        self.assertEqual(result, EMPTY_RESULTS)
        on_waiting.assert_called_once_with()
        self.handle.Close.assert_called_once_with()

    def test_report_connect_deadline_as_unavailable(self):
        with patch.object(pipe_client.pipe_transport, "open_pipe", side_effect=TimeoutError), self.assertRaises(
            PipeClientError
        ) as failure:
            analyze_luggage(REQUEST, timeout_seconds=0.1)
        self.assertEqual(failure.exception.code, "UNAVAILABLE")
        self.assertEqual(str(failure.exception), pipe_client.UNAVAILABLE_MESSAGE)

    def test_busy_pipe_retries_with_wait_named_pipe(self):
        from pipe_transport import open_pipe, win32file, win32pipe, winerror

        busy = pipe_client.pywintypes.error(winerror.ERROR_PIPE_BUSY, "CreateFile", "busy")
        with (
            patch.object(win32file, "CreateFile", side_effect=[busy, self.handle]) as open_file,
            patch.object(win32pipe, "WaitNamedPipe") as wait_pipe,
        ):
            self.assertIs(open_pipe(pipe_client.PIPE_NAME, time.monotonic() + 0.1), self.handle)
        self.assertEqual(open_file.call_count, 2)
        wait_pipe.assert_called_once()
        self.assertIn(wait_pipe.call_args.args[-1], range(1, 101))

    def test_nonexistent_pipe_retries_until_connection_deadline(self):
        from pipe_transport import open_pipe, win32file, winerror

        missing = pipe_client.pywintypes.error(winerror.ERROR_FILE_NOT_FOUND, "CreateFile", "missing")
        with (
            patch.object(win32file, "CreateFile", side_effect=missing) as open_file,
            self.assertRaises(TimeoutError),
        ):
            open_pipe(pipe_client.PIPE_NAME, time.monotonic() + 0.03)
        open_file.assert_called()

    def test_timeout_waiting_for_response_closes_handle(self):
        with (
            patch.multiple(
                pipe_client.pipe_transport,
                open_pipe=MagicMock(return_value=self.handle),
                write=MagicMock(),
                read=MagicMock(side_effect=TimeoutError),
            ),
            self.assertRaises(PipeClientError) as failure,
        ):
            analyze_luggage(REQUEST)
        self.assertEqual(failure.exception.code, "TIMEOUT")
        self.assertEqual(str(failure.exception), pipe_client.TIMEOUT_MESSAGE)
        self.handle.Close.assert_called_once_with()

    def test_timeout_writing_closes_handle_and_never_waits_for_response(self):
        on_waiting = MagicMock()
        with (
            patch.multiple(
                pipe_client.pipe_transport,
                open_pipe=MagicMock(return_value=self.handle),
                write=MagicMock(side_effect=TimeoutError),
            ),
            self.assertRaises(PipeClientError) as failure,
        ):
            analyze_luggage(REQUEST, on_waiting=on_waiting)
        self.assertEqual(failure.exception.code, "TIMEOUT")
        on_waiting.assert_not_called()
        self.handle.Close.assert_called_once_with()

    def test_disconnect_while_receiving_closes_handle(self):
        with (
            patch.multiple(
                pipe_client.pipe_transport,
                open_pipe=MagicMock(return_value=self.handle),
                write=MagicMock(),
                read=MagicMock(return_value=b""),
            ),
            self.assertRaises(PipeClientError) as failure,
        ):
            analyze_luggage(REQUEST)
        self.assertEqual(failure.exception.code, "DISCONNECTED")
        self.handle.Close.assert_called_once_with()

    def test_invalid_response_and_structured_error_codes_are_reported(self):
        responses = (
            (lambda request_id: encode_frame(success_response("other-id", EMPTY_RESULTS)), "INVALID_RESPONSE"),
            (lambda request_id: encode_frame(error_response(request_id, "INVALID_INPUT", "Napačna teža.")),
             "INVALID_INPUT"),
        )
        for responder, error_code in responses:
            with self.subTest(error_code=error_code):
                self.handle.reset_mock()
                receive, send = self._exchange(responder)
                with (
                    patch.multiple(
                        pipe_client.pipe_transport,
                        open_pipe=MagicMock(return_value=self.handle),
                        write=MagicMock(side_effect=receive),
                        read=MagicMock(side_effect=send),
                    ),
                    self.assertRaises(PipeClientError) as failure,
                ):
                    analyze_luggage(REQUEST)
                self.assertEqual(failure.exception.code, error_code)
                self.handle.Close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
