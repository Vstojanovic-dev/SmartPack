"""Slovenian Streamlit UI; all packing data comes through PackingClient."""
import os

import grpc
import streamlit as st

from client import PackingClient


def error_message(error):
    if error.code() == grpc.StatusCode.UNAVAILABLE:
        return 'Povezava s strežnikom ni na voljo. Najprej zaženite gRPC strežnik.'
    messages = {
        grpc.StatusCode.DEADLINE_EXCEEDED: 'Časovna omejitev zahteve je potekla. Poskusite znova.',
        grpc.StatusCode.INVALID_ARGUMENT: 'Neveljavna zahteva. Preverite vnos.',
        grpc.StatusCode.NOT_FOUND: 'Izbrana kategorija ne obstaja več.',
        grpc.StatusCode.FAILED_PRECONDITION: 'Podatki za pakiranje niso na voljo. Preverite podatke na strežniku.',
        grpc.StatusCode.CANCELLED: 'Pretakanje je bilo prekinjeno.',
    }
    return messages.get(error.code(), 'Pri pridobivanju podatkov je prišlo do napake. Poskusite znova.')


def item_list(items):
    return '\n\n'.join(f'{index}. {name} — {category}'
                       for index, (name, category) in enumerate(items, 1))


def main():
    st.set_page_config(page_title='SmartPack – gRPC', page_icon='🧳')
    st.title('SmartPack – gRPC storitev za pakiranje')
    st.caption('Pridobivanje in prikazovanje priporočil za pakiranje prek gRPC povezave.')
    for key, value in [('search_items', None), ('stream_items', []),
                       ('stream_complete', False), ('stream_error', None)]:
        if key not in st.session_state:
            st.session_state[key] = value

    st.button('Ponovno poveži', key='retry')
    target = os.environ.get('SMARTPACK_GRPC_TARGET', '127.0.0.1:50051')
    with PackingClient(target=target) as client:
        connected = True
        try:
            categories = list(client.get_categories().categories)
            st.session_state.categories = categories
        except grpc.RpcError as error:
            st.error(error_message(error))
            connected = False
            categories = st.session_state.get('categories', [])
            if not categories:
                st.stop()

        st.header('Kategorije predmetov')
        category = st.selectbox('Izberi kategorijo', categories)
        if category and connected:
            try:
                items = client.get_items_by_category(category).items
                st.markdown(item_list([(item.name, item.category) for item in items]))
            except grpc.RpcError as error:
                st.error(error_message(error))

        st.header('Iskanje predmetov')
        query = st.text_input('Išči predmet')
        if st.button('Išči', key='search', disabled=not connected):
            if not query.strip():
                st.warning('Vnesite besedilo za iskanje.')
            else:
                try:
                    result = client.search_items(query.strip())
                    st.session_state.search_items = [(item.name, item.category) for item in result.items]
                except grpc.RpcError as error:
                    st.error(error_message(error))
        if st.session_state.search_items is not None:
            if st.session_state.search_items:
                st.markdown(item_list(st.session_state.search_items))
            else:
                st.info('Ni najdenih predmetov.')

        st.header('Pretakanje predmetov (gRPC streaming)')
        selected = st.multiselect('Izberi kategorije za pretakanje', categories)
        start = st.button('Začni pretakanje', key='stream', disabled=not connected)
        status = st.empty()
        counter = st.empty()
        results = st.empty()
        if start and not selected:
            st.warning('Izberite vsaj eno kategorijo.')
        if start and selected:
            st.session_state.stream_items = []
            st.session_state.stream_complete = False
            st.session_state.stream_error = None
            status.info('Pretakanje podatkov...')
            counter.markdown('Prejeti predmeti: 0')
            call = None
            try:
                call = client.stream_packing_items(selected)
                for item in call:
                    st.session_state.stream_items.append((item.name, item.category))
                    results.markdown(item_list(st.session_state.stream_items))
                    counter.markdown(f'Prejeti predmeti: {len(st.session_state.stream_items)}')
                st.session_state.stream_complete = True
            except grpc.RpcError as error:
                st.session_state.stream_error = error_message(error)
            finally:
                if call is not None:
                    call.cancel()

        counter.markdown(f'Prejeti predmeti: {len(st.session_state.stream_items)}')
        if st.session_state.stream_items:
            results.markdown(item_list(st.session_state.stream_items))
        if st.session_state.stream_error:
            status.error(st.session_state.stream_error)
        elif st.session_state.stream_complete:
            status.success('Pretakanje zaključeno.')


if __name__ == '__main__':
    main()
