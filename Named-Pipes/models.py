from dataclasses import dataclass


MAX_ITEMS = 250
MAX_TEXT_LENGTH = 120
MAX_QUANTITY = 1_000_000
MAX_WEIGHT_G = 1_000_000


class ValidationError(ValueError):
    """The request contains invalid luggage or item data."""


@dataclass(frozen=True)
class Luggage:
    type: str
    empty_weight_g: int
    max_weight_g: int


@dataclass(frozen=True)
class Item:
    name: str
    category: str
    quantity: int
    unit_weight_g: int

    @property
    def weight_g(self):
        return self.quantity * self.unit_weight_g


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"Polje »{label}« mora vsebovati besedilo.")
    if len(value) > MAX_TEXT_LENGTH:
        raise ValidationError(f"Polje »{label}« ima lahko največ {MAX_TEXT_LENGTH} znakov.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValidationError(f"Polje »{label}« vsebuje neveljaven znak.") from None
    return value


def _integer(value, label, minimum, maximum):
    # JSON true/false must not be mistaken for the numbers 1 and 0.
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValidationError(
            f"Polje »{label}« mora biti celo število med {minimum} in {maximum}."
        )
    return value


def _validate_item(data, row):
    if not isinstance(data, dict):
        raise ValidationError(f"Podatki o predmetu v vrstici {row} niso veljavni.")
    return Item(
        name=_text(data.get("name"), f"Predmet (vrstica {row})"),
        category=_text(data.get("category"), f"Kategorija (vrstica {row})"),
        quantity=_integer(data.get("quantity"), f"Količina (vrstica {row})", 1, MAX_QUANTITY),
        unit_weight_g=_integer(
            data.get("unit_weight_g"), f"Teža na enoto v gramih (vrstica {row})", 0, MAX_WEIGHT_G
        ),
    )


def validate_analysis_input(request_data):
    """Read the luggage and items from a decoded JSON request."""
    if not isinstance(request_data, dict):
        raise ValidationError("Zahtevek mora biti objekt JSON.")
    luggage_data = request_data.get("luggage")
    if not isinstance(luggage_data, dict):
        raise ValidationError("Podatki o prtljagi morajo biti objekt JSON.")
    items_data = request_data.get("items")
    if not isinstance(items_data, list):
        raise ValidationError("Predmeti morajo biti seznam.")
    if len(items_data) > MAX_ITEMS:
        raise ValidationError(f"Seznam lahko vsebuje največ {MAX_ITEMS} vrstic predmetov.")

    luggage = Luggage(
        type=_text(luggage_data.get("type"), "Vrsta prtljage"),
        empty_weight_g=_integer(
            luggage_data.get("empty_weight_g"), "Teža prazne prtljage v gramih", 0, MAX_WEIGHT_G
        ),
        max_weight_g=_integer(
            luggage_data.get("max_weight_g"), "Največja dovoljena teža v gramih", 1, MAX_WEIGHT_G
        ),
    )
    items = [_validate_item(item, row) for row, item in enumerate(items_data, start=1)]
    return luggage, items
