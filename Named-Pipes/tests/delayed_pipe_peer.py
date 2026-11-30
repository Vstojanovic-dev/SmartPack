"""A separate Win32 pipe process for exercising read and write timeouts."""

from pathlib import Path
import sys
import time

import pywintypes
import win32con
import win32event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pipe_transport
from pipe_protocol import encode_frame, read_frame
from pipe_server import handle_request


def main(pipe_name, event_name, delay, mode):
    signal = win32event.OpenEvent(win32con.EVENT_MODIFY_STATE, False, event_name)
    try:
        handle = pipe_transport.create_pipe(pipe_name)
        try:
            pipe_transport.accept_client(handle)
            request = None
            if mode == "respond":
                deadline = time.monotonic() + 3
                request = read_frame(lambda size: pipe_transport.read(handle, size, deadline))
            win32event.SetEvent(signal)
            time.sleep(float(delay))
            if request is not None:
                frame = encode_frame(handle_request(request))
                try:
                    pipe_transport.write(handle, frame, time.monotonic() + 1)
                except (EOFError, pywintypes.error):
                    pass  # The client has already canceled the delayed request.
        finally:
            handle.Close()
    finally:
        signal.Close()


if __name__ == "__main__":
    main(*sys.argv[1:])
