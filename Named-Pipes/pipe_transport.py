"""Windows byte-mode pipes with one overlapped operation per handle at a time."""

import math
import time

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32pipe
import win32security
import winerror

from pipe_protocol import CHUNK_BYTES

FIRST_PIPE_INSTANCE = 0x00080000
WAIT_SLICE_MS = 100
_LOCAL_PIPE_PREFIX = "\\\\.\\pipe\\"
_BROKEN_PIPE_ERRORS = {
    winerror.ERROR_BROKEN_PIPE,
    winerror.ERROR_NO_DATA,
    winerror.ERROR_PIPE_NOT_CONNECTED,
}


def _check_local_name(pipe_name):
    if not isinstance(pipe_name, str) or not pipe_name.lower().startswith(_LOCAL_PIPE_PREFIX):
        raise ValueError("Ime poimenovane cevi mora biti lokalno.")
    suffix = pipe_name[len(_LOCAL_PIPE_PREFIX):]
    if not suffix or "\\" in suffix or "\x00" in suffix or len(pipe_name) > 256:
        raise ValueError("Ime poimenovane cevi je neveljavno.")


def _security_attributes():
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        sid, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
    finally:
        token.Close()
    owner = win32security.ConvertSidToStringSid(sid)
    attributes = pywintypes.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f"D:P(A;;GA;;;{owner})", win32security.SDDL_REVISION_1
    )
    attributes.bInheritHandle = False
    return attributes


def create_pipe(pipe_name):
    _check_local_name(pipe_name)
    return win32pipe.CreateNamedPipe(
        pipe_name,
        win32pipe.PIPE_ACCESS_DUPLEX | win32file.FILE_FLAG_OVERLAPPED | FIRST_PIPE_INSTANCE,
        win32pipe.PIPE_TYPE_BYTE | win32pipe.PIPE_READMODE_BYTE | win32pipe.PIPE_WAIT
        | win32pipe.PIPE_REJECT_REMOTE_CLIENTS,
        1,
        CHUNK_BYTES,
        CHUNK_BYTES,
        0,
        _security_attributes(),
    )


def _remaining_ms(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Čas za operacijo s poimenovano cevjo je potekel.")
    return math.ceil(remaining * 1000)


def open_pipe(pipe_name, deadline):
    _check_local_name(pipe_name)
    while True:
        interval = min(WAIT_SLICE_MS, _remaining_ms(deadline))
        try:
            return win32file.CreateFile(
                pipe_name,
                win32con.GENERIC_READ | win32con.GENERIC_WRITE,
                0,
                None,
                win32con.OPEN_EXISTING,
                win32file.FILE_FLAG_OVERLAPPED | win32con.SECURITY_SQOS_PRESENT
                | win32file.SECURITY_IDENTIFICATION,
                None,
            )
        except pywintypes.error as error:
            if error.winerror == winerror.ERROR_FILE_NOT_FOUND:
                time.sleep(interval / 1000)
                continue
            if error.winerror != winerror.ERROR_PIPE_BUSY:
                raise

        try:
            win32pipe.WaitNamedPipe(pipe_name, interval)
        except pywintypes.error as error:
            if error.winerror not in (winerror.ERROR_FILE_NOT_FOUND, winerror.ERROR_SEM_TIMEOUT):
                raise


def _cancel_and_wait(handle, operation):
    # This function runs on the issuing thread, with one pending I/O per handle.
    try:
        win32file.CancelIo(handle)
    finally:
        try:
            win32file.GetOverlappedResult(handle, operation, True)
        except pywintypes.error:
            pass  # The canceled I/O can finish with ERROR_OPERATION_ABORTED.


def _overlapped(handle, issue, deadline, stop_requested=None):
    if stop_requested is not None and stop_requested():
        raise InterruptedError
    if deadline is not None:
        _remaining_ms(deadline)
    operation = pywintypes.OVERLAPPED()
    event = win32event.CreateEvent(None, True, False, None)
    operation.hEvent = event
    status = None
    try:
        try:
            status = issue(operation)
            if status == winerror.ERROR_PIPE_CONNECTED:
                return 0
            if status == winerror.ERROR_IO_PENDING:
                while True:
                    if stop_requested is not None and stop_requested():
                        raise InterruptedError
                    interval = WAIT_SLICE_MS
                    if deadline is not None:
                        interval = min(interval, _remaining_ms(deadline))
                    if win32event.WaitForSingleObject(event, interval) == win32event.WAIT_OBJECT_0:
                        break
            return win32file.GetOverlappedResult(handle, operation, False)
        except BaseException:
            if status == winerror.ERROR_IO_PENDING:
                _cancel_and_wait(handle, operation)
            raise
    finally:
        event.Close()


def accept_client(handle, stop_requested=None):
    _overlapped(handle, lambda operation: win32pipe.ConnectNamedPipe(handle, operation), None, stop_requested)


def read(handle, size, deadline, stop_requested=None):
    buffer = win32file.AllocateReadBuffer(size)
    try:
        received = _overlapped(
            handle, lambda operation: win32file.ReadFile(handle, buffer, operation)[0], deadline, stop_requested
        )
    except pywintypes.error as error:
        if error.winerror in _BROKEN_PIPE_ERRORS:
            return b""
        raise
    return bytes(buffer[:received])


def write(handle, frame, deadline, stop_requested=None):
    offset = 0
    while offset < len(frame):
        block = frame[offset:offset + CHUNK_BYTES]
        sent = _overlapped(
            handle, lambda operation: win32file.WriteFile(handle, block, operation)[0], deadline, stop_requested
        )
        if sent == 0:
            raise EOFError("Povezava je bila prekinjena med pošiljanjem sporočila.")
        offset += sent


def disconnect_client(handle):
    try:
        win32pipe.DisconnectNamedPipe(handle)
    except pywintypes.error as error:
        if error.winerror not in _BROKEN_PIPE_ERRORS:
            raise
