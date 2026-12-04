"""Página inicial provisória — serve para testar a instalação (Docker) na fase 0."""

import streamlit as st

from ods_core import __version__

st.set_page_config(page_title="App ODS", page_icon="🌍")
st.title("App de Aderência de Programas aos ODS")
st.write(f"Versão {__version__} — instalação funcionando.")
st.info("Em construção: as funcionalidades chegam a partir da fase 1.")
