"""Entrada da interface web: login, link do gestor e menu por perfil."""

import streamlit as st

from ods_app import estado, marca
from ods_app.paginas import (
    andamento,
    ciclos,
    conta,
    entrar,
    importar,
    links,
    painel,
    pendencias,
    processar,
    questionario,
    revisao,
    usuarios,
)
from ods_core import __version__
from ods_core.banco.acesso import pode

st.set_page_config(page_title="App ODS", page_icon=marca.roda(), layout="wide")
st.logo(marca.logo_menu(), size="large", icon_image=marca.roda())

erro_link = estado.tratar_link_de_acesso()
if erro_link:
    st.session_state["aviso_login"] = erro_link

with estado.sessao() as s:
    usuario = estado.usuario_logado(s)
    perfil = usuario.perfil if usuario else None
    nome = usuario.nome if usuario else None
    via_link = st.session_state.get("via_link", False)
    lista_ciclos = [(c.id, c.ano, c.estado) for c in estado.ciclos(s)]

if usuario is None:
    pagina = st.navigation([st.Page(entrar.pagina, title="Entrar", icon="🔑")])
else:
    grupos: dict[str, list] = {}
    if pode(usuario, "responder"):
        grupos.setdefault("Coleta", []).append(
            st.Page(questionario.pagina, title="Questionário", icon="📝", url_path="questionario")
        )
    if pode(usuario, "ver_andamento"):
        grupos.setdefault("Coleta", []).append(
            st.Page(andamento.pagina, title="Andamento", icon="📊", url_path="andamento")
        )
    if pode(usuario, "ver_resultados"):
        grupos.setdefault("Resultados", []).append(
            st.Page(painel.pagina, title="Painel de resultados", icon="📈", url_path="painel")
        )
    if pode(usuario, "gerenciar_ciclo") and not via_link:
        grupos["Administração"] = [
            st.Page(ciclos.pagina, title="Ciclos e cadastros", icon="🗂️", url_path="ciclos"),
            st.Page(links.pagina, title="Links dos gestores", icon="🔗", url_path="links"),
            st.Page(importar.pagina, title="Importar respostas", icon="📥", url_path="importar"),
            st.Page(processar.pagina, title="Processar", icon="⚙️", url_path="processar"),
            st.Page(pendencias.pagina, title="Pendências", icon="⚠️", url_path="pendencias"),
            st.Page(revisao.pagina, title="Revisão e publicação", icon="✅", url_path="revisao"),
            st.Page(usuarios.pagina, title="Usuários", icon="👥", url_path="usuarios"),
        ]
    if not via_link:
        grupos.setdefault("Conta", []).append(
            st.Page(conta.pagina, title="Minha conta", icon="👤", url_path="conta")
        )
    if not grupos:
        grupos["Início"] = [st.Page(conta.pagina, title="Minha conta", icon="👤")]
    pagina = st.navigation(grupos)

    with st.sidebar:
        st.caption(f"{nome} · {perfil}")
        if lista_ciclos and not via_link and perfil in ("administrador", "gerencia"):
            atual = st.session_state.get("ciclo_id") or lista_ciclos[0][0]
            ids = [c[0] for c in lista_ciclos]
            escolha = st.selectbox(
                "Ciclo",
                ids,
                index=ids.index(atual) if atual in ids else 0,
                format_func=lambda i: next(
                    f"{a} — {estado.ESTADOS[e]}" for c, a, e in lista_ciclos if c == i
                ),
            )
            st.session_state["ciclo_id"] = escolha
        if st.button("Sair", use_container_width=True):
            with estado.sessao() as s:
                from ods_core.banco.auditoria import registrar

                registrar(
                    s,
                    "logout",
                    "usuario",
                    st.session_state.get("usuario_id"),
                    st.session_state.get("usuario_id"),
                )
            estado.sair()
            st.rerun()
        st.caption(f"Versão {__version__}")

st.html(marca.faixa_topo())
pagina.run()
