import streamlit as st

st.title('SmartPack – potovanja in pakiranje')
st.write('Izberite eno od petih povezanih vaj. Med njimi se premikajte v stranskem meniju.')
features = [
    ('portal/xml.py', 'XML / JSON potovanja', 'Lokalne destinacije, aktivnosti in filtri potovanj z izvozom JSON ter XML.'),
    ('portal/parser_page.py', 'Wikivoyage parser', 'Pregled shranjenih predmetov. Ročna osvežitev potrebuje internet in vaš kontakt za Wikimedia.'),
    ('portal/open_data.py', 'Odprti podatki', 'Statistika turističnih prihodov po občinah, grafi in primerjava. Ob odprtju prenese javne podatke SURS.'),
    ('portal/ai.py', 'AI pakiranje', 'Geoapify določi lokacijo, ločen API Open-Meteo pridobi vremensko napoved, Gemini pripravi seznam. Generiranje potrebuje internet ter ključa Gemini in Geoapify.'),
    ('portal/grpc_page.py', 'gRPC pakiranje', 'Kategorije, iskanje in pretočni prikaz prek lokalnega gRPC strežnika; start.bat ga zažene sam.'),
]
for path, title, description in features:
    with st.container(border=True):
        st.page_link(path, label=title)
        st.write(description)
st.caption('Domov ne pošilja zahtev zunanjim storitvam. Parser osveži skupni vir, ki ga uporabljata tudi AI in gRPC.')
