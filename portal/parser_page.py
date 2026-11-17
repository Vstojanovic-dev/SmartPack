import json
import os
import streamlit as st
from portal.services import local_module, refresh_parser

parser = local_module('Parser', 'parser')
st.title('Wikivoyage – parser seznama za pakiranje')
st.write('Pregled lokalnega vira; prenos se izvede samo ob izrecni osvežitvi.')
with st.form('parser_refresh'):
    contact = st.text_input('Kontakt za Wikimedia (e-pošta ali https:// URL)', value=os.environ.get('SMARTPACK_CONTACT', ''))
    refresh = st.form_submit_button('Osveži iz Wikivoyage')
if refresh:
    try:
        with st.spinner('Preverjam robots.txt, prenašam in razčlenjujem HTML …'):
            refresh_parser(contact)
        st.success('Podatki so osveženi. Novi vir uporabljata tudi AI in gRPC.')
    except (parser.ParserError, ValueError, OSError) as error:
        st.error(f'Osvežitev ni uspela: {error}')
        st.info('Prejšnja datoteka ostane nespremenjena.')
try:
    data = json.loads(parser.OUTPUT_FILE.read_text(encoding='utf-8'))
    st.caption(f"Vir: {data.get('source', 'Wikivoyage')} · Pridobljeno: {data.get('retrieved_at', 'neznano')} · {data.get('license', '')}")
    st.write(data.get('attribution', ''))
    st.markdown(f"[Izvirni članek]({parser.SOURCE_URL}) · [Zgodovina članka]({parser.SOURCE_URL}?action=history)")
    categories = data['categories']
    st.metric('Kategorije', len(categories))
    st.metric('Predmeti', sum(len(c['items']) for c in categories))
    for category in categories:
        with st.expander(f"{category['name']} ({len(category['items'])})"):
            for item in category['items']:
                st.write('• ' + item)
except (OSError, ValueError, KeyError, TypeError) as error:
    st.error(f'Lokalnega vira ni mogoče prebrati: {error}')
