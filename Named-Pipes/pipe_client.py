"""Synchronous entry point for one bounded request to the Windows pipe."""

import math
import sys
import time
import uuid

from pipe_protocol import ACTION, PIPE_NAME, ProtocolError, encode_frame, read_frame, validate_response

if sys.platform == "win32":
    try:
        import pywintypes
        import pipe_transport
    except ModuleNotFoundError:
        pipe_transport = None
else:
    pipe_transport = None

UNAVAILABLE_MESSAGE = "Strežnik trenutno ni dosegljiv. Zaženite strežnik in poskusite znova."
TIMEOUT_MESSAGE = "Strežnik se ni odzval v predvidenem času. Poskusite znova."
DISCONNECTED_MESSAGE = "Povezava s strežnikom je bila prekinjena. Poskusite znova."


class PipeClientError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def analyze_luggage(request_data, timeout_seconds=3.0, *, pipe_name=PIPE_NAME, on_waiting=None):
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("Časovna omejitev mora biti pozitivno končno število.")
    deadline = time.monotonic() + timeout_seconds
    if pipe_transport is None:
        raise PipeClientError("UNAVAILABLE", "Poimenovane cevi zahtevajo Windows in nameščeni pywin32.")
    if not isinstance(request_data, dict):
        raise PipeClientError("INVALID_REQUEST", "Zahtevek mora vsebovati podatke o prtljagi in predmetih.")

    request_id = str(uuid.uuid4())
    request = {
        "request_id": request_id,
        "action": ACTION,
        "luggage": request_data.get("luggage"),
        "items": request_data.get("items"),
    }
    try:
        frame = encode_frame(request)
    except ProtocolError as error:
        raise PipeClientError("INVALID_REQUEST", str(error)) from error

    try:
        handle = pipe_transport.open_pipe(pipe_name, deadline)
    except (TimeoutError, pywintypes.error) as error:
        raise PipeClientError("UNAVAILABLE", UNAVAILABLE_MESSAGE) from error

    try:
        pipe_transport.write(handle, frame, deadline)
        if on_waiting is not None:
            on_waiting()
        response = validate_response(
            read_frame(lambda size: pipe_transport.read(handle, size, deadline)), request_id
        )
    except TimeoutError as error:
        raise PipeClientError("TIMEOUT", TIMEOUT_MESSAGE) from error
    except (EOFError, pywintypes.error) as error:
        raise PipeClientError("DISCONNECTED", DISCONNECTED_MESSAGE) from error
    except ProtocolError as error:
        raise PipeClientError("INVALID_RESPONSE", str(error)) from error
    finally:
        handle.Close()

    if not response["success"]:
        raise PipeClientError(response["error"]["code"], response["error"]["message"])
    return response["data"]
