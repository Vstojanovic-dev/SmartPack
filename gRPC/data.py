"""Read the small, existing Wikivoyage dataset afresh for each request."""

import json
from pathlib import Path

DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / 'Parser' / 'data' / 'packing_data.json'


class DataError(ValueError):
    """The source dataset is missing or contains no usable categories."""


def normalize_text(value):
    return ' '.join(value.split()) if isinstance(value, str) else ''


def load_packing_data(path=None):
    path = Path(path) if path is not None else DEFAULT_DATA_PATH
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DataError('Podatkovne datoteke ni mogoče prebrati.') from exc
    if not isinstance(payload, dict) or not isinstance(payload.get('categories'), list):
        raise DataError('Podatki morajo vsebovati seznam kategorij.')
    result = {}
    for entry in payload['categories']:
        if not isinstance(entry, dict) or not isinstance(entry.get('items'), list):
            continue
        name = normalize_text(entry.get('name'))
        if not name:
            continue
        items = [normalize_text(item) for item in entry['items']]
        items = [item for item in items if item]
        if items:
            result[name] = list(dict.fromkeys(result.get(name, []) + items))
    if not result:
        raise DataError('Podatki ne vsebujejo veljavnih kategorij s predmeti.')
    return result
