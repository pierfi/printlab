"""Entry point of the Streamlit interface (``printlab ui``, ADR-003). It only wires the pages:
every action calls the same module functions as the CLI."""

import streamlit as st

from printlab.ui import state
from printlab.ui.views import curva, esperimenti, foglio, misura, negativo, profili

PAGES = [
    st.Page(esperimenti.render, title="Esperimenti", url_path="esperimenti", default=True),
    st.Page(foglio.render, title="Foglio", url_path="foglio"),
    st.Page(misura.render, title="Misura", url_path="misura"),
    st.Page(curva.render, title="Curva", url_path="curva"),
    st.Page(negativo.render, title="Negativo", url_path="negativo"),
    st.Page(profili.render, title="Profili", url_path="profili"),
]


def main() -> None:
    st.set_page_config(page_title="Print Lab", page_icon="🖼️", layout="wide")
    page = st.navigation(PAGES)
    state.sidebar()
    page.run()


main()
