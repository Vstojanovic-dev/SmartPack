"""SmartPack: skupni portal za pet vaj."""
import streamlit as st

st.set_page_config(page_title='SmartPack | Portal', page_icon='🧳', layout='wide')
# Keep checklist progress while navigating to another exercise.
for key in list(st.session_state):
    if key.startswith('packed_'):
        st.session_state[key] = st.session_state[key]

pages = [
    st.Page('portal/home.py', title='Domov', icon='🏠', default=True),
    st.Page('portal/xml.py', title='XML / JSON potovanja', icon='🗺️', url_path='xml'),
    st.Page('portal/parser_page.py', title='Wikivoyage parser', icon='📖', url_path='parser'),
    st.Page('portal/open_data.py', title='Odprti podatki', icon='📊', url_path='open-data'),
    st.Page('portal/ai.py', title='AI pakiranje', icon='✨', url_path='ai'),
    st.Page('portal/grpc_page.py', title='gRPC pakiranje', icon='🔌', url_path='grpc'),
]
with st.sidebar:
    st.caption('SmartPack · vse vaje na enem mestu')
st.navigation(pages).run()
