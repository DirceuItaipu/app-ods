"""Links individuais dos gestores (§7.2): o app gera, o administrador envia."""

import io

import streamlit as st

from ods_app import estado
from ods_core.banco.acesso import gerar_links_do_ciclo, validade_padrao


def pagina() -> None:
    st.title("Links dos gestores")
    with estado.sessao() as s:
        estado.exigir_pagina(s, "gerenciar_ciclo")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Crie um ciclo primeiro.")
            return
        ano, validade = ciclo.ano, validade_padrao(ciclo)
    st.write(
        "O app **não envia e-mails**. Gere a lista abaixo e envie a cada gestor o link dele pelo "
        "e-mail corporativo. Cada link dá acesso só aos programas do próprio gestor e vale até "
        f"**{validade:%d/%m/%Y}** (fim do prazo da coleta)."
    )
    st.warning(
        "Gerar a lista **substitui** os links anteriores deste ciclo: os antigos deixam de "
        "funcionar. Os links aparecem uma única vez — baixe a planilha antes de sair."
    )
    endereco = st.text_input("Endereço do app (como os gestores o acessam)", estado.ENDERECO_APP)
    if st.button("Gerar links de todos os respondentes", type="primary"):
        with estado.sessao() as s:
            tabela = gerar_links_do_ciclo(
                s, estado.ciclo_atual(s), endereco, estado.usuario_logado(s).id
            )
        st.session_state["links_gerados"] = tabela
    tabela = st.session_state.get("links_gerados")
    if tabela is not None:
        if tabela.empty:
            st.info("Nenhum respondente cadastrado nos programas do ciclo.")
            return
        st.success(f"{len(tabela)} links gerados.")
        buffer = io.BytesIO()
        tabela.to_excel(buffer, index=False)
        st.download_button(
            "Baixar lista (Excel)", buffer.getvalue(), f"links_{ano}.xlsx", type="primary"
        )
        st.dataframe(tabela, hide_index=True, use_container_width=True)
