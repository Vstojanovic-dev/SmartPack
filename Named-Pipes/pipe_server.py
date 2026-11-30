"""Standalone SmartPack server for analysis over a local Windows named pipe."""

import argparse
import signal
import sys
import time

from luggage_analyzer import analyze_luggage
from models import ValidationError, validate_analysis_input
from pipe_protocol import (
    ACTION,
    CHUNK_BYTES,
    PIPE_NAME,
    MessageSizeError,
    ProtocolError,
    encode_frame,
    error_response,
    read_frame,
    success_response,
    valid_request_id,
)

EXCHANGE_TIMEOUT_SECONDS = 3.0
PEER_CLOSE_TIMEOUT_SECONDS = 1.0


def handle_request(request):
    request_id = request.get("request_id") if isinstance(request, dict) else None
    if not valid_request_id(request_id):
        return error_response(None, "INVALID_INPUT", "Zahtevek mora imeti veljaven identifikator.")
    if request.get("action") != ACTION:
        return error_response(request_id, "UNKNOWN_ACTION", "Zahtevana operacija ni podprta.")
    try:
        luggage, items = validate_analysis_input(request)
    except ValidationError as error:
        return error_response(request_id, "INVALID_INPUT", str(error))
    return success_response(request_id, analyze_luggage(luggage, items))


def _exchange(handle, transport, stop_requested):
    deadline = time.monotonic() + EXCHANGE_TIMEOUT_SECONDS
    try:
        request = read_frame(lambda size: transport.read(handle, size, deadline, stop_requested))
    except MessageSizeError as error:
        response = error_response(None, "MESSAGE_TOO_LARGE", str(error))
    except ProtocolError as error:
        response = error_response(None, "INVALID_JSON", str(error))
    else:
        response = handle_request(request)

    transport.write(handle, encode_frame(response), deadline, stop_requested)
    # DisconnectNamedPipe discards unread response bytes. The client reads the
    # complete frame and closes. An overlapped read keeps that wait bounded.
    deadline = time.monotonic() + PEER_CLOSE_TIMEOUT_SECONDS
    while transport.read(handle, CHUNK_BYTES, deadline, stop_requested):
        pass


def serve(pipe_name, stop_requested):
    import pywintypes
    import pipe_transport as transport

    handle = transport.create_pipe(pipe_name)
    try:
        print("SmartPack strežnik za analizo prtljage", flush=True)
        print("Poimenovana cev je pripravljena. Čakanje na odjemalca ...", flush=True)
        while not stop_requested():
            try:
                transport.accept_client(handle, stop_requested)
                _exchange(handle, transport, stop_requested)
            except InterruptedError:
                break
            except (EOFError, TimeoutError, pywintypes.error):
                # A failed or incomplete exchange affects only this connection.
                pass
            finally:
                transport.disconnect_client(handle)
    finally:
        handle.Close()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="SmartPack strežnik za analizo prtljage")
    parser.add_argument("--pipe-name", default=PIPE_NAME, help="Ime lokalne poimenovane cevi")
    args = parser.parse_args()
    if sys.platform != "win32":
        print("Strežnik za poimenovane cevi zahteva Windows.", file=sys.stderr)
        return 1
    try:
        import pywintypes
    except ModuleNotFoundError:
        print("Namestite odvisnosti iz requirements.txt.", file=sys.stderr)
        return 1

    stopping = False

    def request_stop(_signum, _frame):
        nonlocal stopping
        # Observe Ctrl+C after Win32 has reported whether I/O is pending.
        stopping = True

    previous_handler = signal.signal(signal.SIGINT, request_stop)
    try:
        serve(args.pipe_name, lambda: stopping)
    except (ValueError, pywintypes.error):
        print("Strežnik poimenovane cevi ni mogel nadaljevati.", file=sys.stderr)
        return 1
    finally:
        signal.signal(signal.SIGINT, previous_handler)
    print("Strežnik je ustavljen.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
