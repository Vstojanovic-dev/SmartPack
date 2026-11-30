"""UTF-8 JSON framed with a four-byte unsigned little-endian length."""

import json
import math
import struct

PIPE_NAME = r"\\.\pipe\smartpack_luggage_analyzer"
ACTION = "analyze_luggage"
MAX_MESSAGE_BYTES = 256 * 1024
CHUNK_BYTES = 4096
HEADER = struct.Struct("<I")
MAX_SAFE_INTEGER = (1 << 53) - 1


class ProtocolError(ValueError):
    pass


class MessageSizeError(ProtocolError):
    pass


def _bad_json_constant(value):
    raise ValueError(value)


def encode_frame(message):
    try:
        payload = json.dumps(
            message, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as error:
        raise ProtocolError("Sporočila ni mogoče zapisati kot JSON.") from error
    if len(payload) > MAX_MESSAGE_BYTES:
        raise MessageSizeError("Sporočilo je preveliko.")
    return HEADER.pack(len(payload)) + payload


def decode_payload(payload):
    try:
        return json.loads(payload.decode("utf-8"), parse_constant=_bad_json_constant)
    except (ValueError, RecursionError) as error:
        raise ProtocolError("Sporočilo mora biti veljaven JSON v zapisu UTF-8.") from error


def _read_exact(read, size):
    data = bytearray()
    while len(data) < size:
        block = read(min(CHUNK_BYTES, size - len(data)))
        if not block:
            raise EOFError("Povezava je bila prekinjena med branjem sporočila.")
        data.extend(block)
    return data


def read_frame(read):
    (size,) = HEADER.unpack(_read_exact(read, HEADER.size))
    if not 0 < size <= MAX_MESSAGE_BYTES:
        raise MessageSizeError("Dolžina sporočila je neveljavna.")
    return decode_payload(_read_exact(read, size))


def valid_request_id(value):
    return isinstance(value, str) and len(value) <= 128 and _nonempty_text(value)


def success_response(request_id, data):
    return {"request_id": request_id, "success": True, "data": data, "error": None}


def error_response(request_id, code, message):
    return {
        "request_id": request_id,
        "success": False,
        "data": None,
        "error": {"code": code, "message": message},
    }


def _nonnegative_int(value):
    return type(value) is int and 0 <= value <= MAX_SAFE_INTEGER


def _positive_int(value):
    return _nonnegative_int(value) and value > 0


def _nonempty_text(value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _category(entry):
    return (
        isinstance(entry, dict)
        and _nonempty_text(entry.get("category"))
        and _nonnegative_int(entry.get("weight_g"))
    )


def _item(entry):
    return (
        isinstance(entry, dict)
        and _nonempty_text(entry.get("name"))
        and _positive_int(entry.get("quantity"))
        and _nonnegative_int(entry.get("weight_g"))
    )


def _valid_results(data):
    if not isinstance(data, dict):
        return False

    nonnegative_int_fields = (
        "total_items_quantity",
        "items_weight_g",
        "empty_luggage_weight_g",
        "total_weight_g",
        "remaining_weight_g",
        "overweight_g",
    )
    if not all(_nonnegative_int(data.get(field)) for field in nonnegative_int_fields):
        return False
    if not _positive_int(data.get("max_weight_g")) or type(data.get("is_overweight")) is not bool:
        return False

    utilization = data.get("utilization_percent")
    if not (_nonnegative_int(utilization) or (
        type(utilization) is float and math.isfinite(utilization) and utilization >= 0
    )):
        return False

    categories = data.get("category_weights")
    if not isinstance(categories, list) or not all(_category(entry) for entry in categories):
        return False
    if "heaviest_item" not in data or "heaviest_category" not in data:
        return False
    if data["total_items_quantity"] == 0:
        return not categories and data["heaviest_item"] is None and data["heaviest_category"] is None
    return bool(categories) and _item(data["heaviest_item"]) and _category(data["heaviest_category"])


def validate_response(message, request_id):
    if not isinstance(message, dict) or not {"request_id", "success", "data", "error"} <= message.keys():
        raise ProtocolError("Odgovor strežnika nima pričakovane oblike.")
    if message["request_id"] != request_id:
        raise ProtocolError("Odgovor strežnika se ne ujema s poslanim zahtevkom.")

    if message["success"] is True and message["error"] is None and _valid_results(message["data"]):
        return message
    error = message["error"]
    if (
        message["success"] is False
        and message["data"] is None
        and isinstance(error, dict)
        and _nonempty_text(error.get("code"))
        and _nonempty_text(error.get("message"))
    ):
        return message
    raise ProtocolError("Odgovor strežnika ne vsebuje veljavnega rezultata ali napake.")
