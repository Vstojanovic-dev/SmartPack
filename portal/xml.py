import streamlit as st
from portal.services import local_module, trip_exports

st.title('XML / JSON – potovanja')
xml = local_module('XML-JSON', 'main')
try:
    records = xml.nalozi_podatke()
    destination = st.selectbox('Destinacija', ['Vse'] + sorted({r['destinacija']['naziv'] for r in records}), key='xml_destination')
    luggage = st.selectbox('Vrsta prtljage', ['Vse'] + sorted(xml.DOVOLJENA_PRTLJAGA), key='xml_luggage')
    since = st.date_input('Odhodi od datuma (neobvezno)', value=None, key='xml_since')
    selected = xml.filtriraj_potovanja(records, od_datuma=since, destinacija=None if destination == 'Vse' else destination, tip_prtljage=None if luggage == 'Vse' else luggage)
    st.metric('Najdena potovanja', len(selected))
    for record in selected:
        with st.expander(f"{record['id']} · {record['destinacija']['naziv']} · {record['datum_odhoda']}"):
            st.write(record['destinacija'])
            st.write(f"Vrnitev: {record['datum_vrnitve']} · {record['tip_prtljage']} · {record['max_teza']:g} kg")
            st.table(record['aktivnosti'])
    if not selected:
        st.info('Nobeno potovanje ne ustreza izbranim filtrom.')
    exports = trip_exports(selected)
    st.download_button('Prenesi JSON', exports['json'], file_name='potovanja.json', mime='application/json')
    st.download_button('Prenesi XML', exports['xml'], file_name='potovanja.xml', mime='application/xml')
except (xml.NapakaPodatkov, ValueError, OSError) as error:
    st.error(f'Podatkov ni mogoče obdelati: {error}')
