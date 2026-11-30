"""Streamlit client for the SmartPack luggage analysis server."""

from decimal import Decimal, ROUND_HALF_UP

import pandas as pd
import streamlit as st

import pipe_client
from default_data import DEFAULT_ITEMS, LUGGAGE_PRESETS
from models import (
    MAX_QUANTITY,
    MAX_TEXT_LENGTH,
    MAX_WEIGHT_G,
    ValidationError,
    validate_analysis_input,
)


TITLE = "SmartPack – Analiza teže prtljage"
NOT_CHECKED = "Povezava še ni bila preverjena."
REACHABLE = "Strežnik je dosegljiv."
UNREACHABLE = "Strežnik ni dosegljiv."
STALE = "Za prikaz aktualnih rezultatov znova analizirajte prtljago."
ITEM_COLUMNS = {
    "name": "string",
    "category": "string",
    "quantity": "float64",
    "unit_weight_g": "float64",
}


def apply_luggage_preset():
    state = st.session_state
    empty_g, limit_g = LUGGAGE_PRESETS[state.luggage_type]
    state.empty_weight_kg = empty_g / 1000
    state.max_weight_kg = limit_g / 1000


def reset_defaults():
    apply_luggage_preset()
    st.session_state.editor_version += 1
    st.session_state.analysis_error = None


def edit_items():
    # A dynamic editor stores edits relative to its original rows. Keep that base
    # fixed across reruns and use a new key to clear its edits when resetting.
    original = pd.DataFrame(DEFAULT_ITEMS, columns=list(ITEM_COLUMNS)).astype(ITEM_COLUMNS)
    edited = st.data_editor(
        original,
        key=f"items_editor_{st.session_state.editor_version}",
        num_rows="dynamic",
        hide_index=True,
        alt="Urejevalna tabela predmetov v prtljagi",
        column_config={
            "name": st.column_config.TextColumn("Predmet", required=True, max_chars=MAX_TEXT_LENGTH),
            "category": st.column_config.TextColumn("Kategorija", required=True, max_chars=MAX_TEXT_LENGTH),
            "quantity": st.column_config.NumberColumn(
                "Količina", required=True, default=1, min_value=1, max_value=MAX_QUANTITY, step=1,
            ),
            "unit_weight_g": st.column_config.NumberColumn(
                "Teža na enoto (g)", required=True, min_value=0, max_value=MAX_WEIGHT_G, step=1,
            ),
        },
    )
    items = []
    for row in edited.to_dict(orient="records"):
        # Pandas uses floating values to retain both empty and fractional cells.
        # Preserve invalid fractions for validation instead of truncating them.
        for field in ("quantity", "unit_weight_g"):
            value = row[field]
            if pd.isna(value):
                row[field] = None
            elif isinstance(value, float) and value.is_integer():
                row[field] = int(value)
        items.append(row)
    return items


def kg_to_grams(value):
    if value is None:
        return None
    grams = Decimal(str(value)) * 1000
    if not grams.is_finite():
        return None
    return int(grams.to_integral_value(rounding=ROUND_HALF_UP))


def kg(grams):
    return f"{grams / 1000:.3f}".rstrip("0").rstrip(".").replace(".", ",") + " kg"


def show_results(data):
    st.header("Rezultati analize")
    metrics = (
        ("Skupna teža predmetov", "items_weight_g"),
        ("Teža prazne prtljage", "empty_luggage_weight_g"),
        ("Skupna teža prtljage", "total_weight_g"),
        ("Največja dovoljena teža", "max_weight_g"),
    )
    for column, (label, key) in zip(st.columns(len(metrics)), metrics):
        column.metric(label, kg(data[key]))

    if data["is_overweight"]:
        st.warning(f"Prtljaga presega dovoljeno težo. Prekoračitev znaša {kg(data['overweight_g'])}.")
    else:
        st.success(f"Prtljaga je znotraj dovoljene omejitve. Na voljo je še {kg(data['remaining_weight_g'])}.")

    percent = data["utilization_percent"]
    display_percent = f"{percent:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    st.progress(min(percent / 100, 1.0), text=f"Izkoristek dovoljene teže: {display_percent} %")
    st.metric("Število enot predmetov", data["total_items_quantity"])

    heaviest_item = data["heaviest_item"]
    if heaviest_item is not None:
        st.write("**Najtežji predmet po skupni teži vrstice**")
        st.text(f"{heaviest_item['name']} · Količina {heaviest_item['quantity']} · {kg(heaviest_item['weight_g'])}")

    heaviest_category = data["heaviest_category"]
    if heaviest_category is not None:
        st.write("**Najtežja kategorija**")
        st.text(f"{heaviest_category['category']} · {kg(heaviest_category['weight_g'])}")

    if data["category_weights"]:
        st.subheader("Porazdelitev teže po kategorijah")
        categories = pd.DataFrame(data["category_weights"])
        chart = pd.DataFrame({"Kategorija": categories["category"], "Teža (kg)": categories["weight_g"] / 1000})
        st.bar_chart(
            chart, x="Kategorija", y="Teža (kg)", horizontal=True,
            alt="Primerjava teže predmetov po kategorijah v kilogramih",
        )


def submit_analysis(request_data, status):
    state = st.session_state
    state.result_current = False
    state.analysis_error = None
    try:
        validate_analysis_input(request_data)
    except ValidationError as error:
        state.analysis_error = (request_data, str(error))
        return

    status.caption("Povezovanje s strežnikom ...")
    try:
        with st.spinner("Analiza prtljage ..."):
            result = pipe_client.analyze_luggage(
                request_data, on_waiting=lambda: status.caption("Čakanje na odgovor ..."),
            )
    except pipe_client.PipeClientError as error:
        state.analysis_error = (request_data, str(error))
        if error.code in {"UNAVAILABLE", "TIMEOUT", "DISCONNECTED"}:
            state.server_status = UNREACHABLE
        elif error.code != "INVALID_REQUEST":
            state.server_status = REACHABLE
    else:
        state.server_status = REACHABLE
        state.last_result = (request_data, result)
        state.result_current = True


def main():
    st.set_page_config(page_title=TITLE, layout="wide")
    st.set_option("client.toolbarMode", "minimal")
    st.set_option("client.disableDataExport", True)
    state = st.session_state
    if "luggage_type" not in state:
        state.luggage_type = next(iter(LUGGAGE_PRESETS))
        apply_luggage_preset()
    state.setdefault("editor_version", 0)
    state.setdefault("server_status", NOT_CHECKED)
    state.setdefault("analysis_error", None)
    state.setdefault("last_result", None)
    state.setdefault("result_current", False)

    st.title(TITLE)
    st.caption("Preverite skupno težo svoje prtljage in izkoristek dovoljene teže.")
    status = st.empty()
    status.caption(state.server_status)

    st.header("Nastavitve prtljage")
    st.selectbox("Vrsta prtljage", list(LUGGAGE_PRESETS), key="luggage_type", on_change=apply_luggage_preset)
    empty, maximum = st.columns(2)
    number_options = {"max_value": MAX_WEIGHT_G / 1000, "step": 0.001, "format": "%.3f"}
    empty.number_input("Teža prazne prtljage (kg)", min_value=0.0, key="empty_weight_kg", **number_options)
    maximum.number_input("Največja dovoljena teža (kg)", min_value=0.001, key="max_weight_kg", **number_options)
    st.caption("Privzete vrednosti so okvirne in jih lahko prilagodite svojim potrebam.")

    st.header("Seznam predmetov")
    st.caption("Predmet dodate v prazni vrstici na dnu. Za brisanje označite vrstico in pritisnite Delete.")
    state.current_items = edit_items()
    st.button("Ponastavi privzete vrednosti", key="reset_defaults", on_click=reset_defaults)

    request_data = {
        "luggage": {
            "type": state.luggage_type,
            "empty_weight_g": kg_to_grams(state.empty_weight_kg),
            "max_weight_g": kg_to_grams(state.max_weight_kg),
        },
        "items": state.current_items,
    }
    if state.last_result is not None and request_data != state.last_result[0]:
        state.result_current = False
    if st.button("Analiziraj prtljago", key="analyze_luggage", type="primary"):
        submit_analysis(request_data, status)
        status.caption(state.server_status)

    if state.analysis_error is not None and request_data == state.analysis_error[0]:
        st.error(state.analysis_error[1])
    if state.last_result is not None:
        if state.result_current:
            show_results(state.last_result[1])
        else:
            st.info(STALE)


if __name__ == "__main__":
    main()
