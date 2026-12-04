"""Pendências do último processamento e suas resoluções (§6.3, §6.4)."""

import streamlit as st
from sqlalchemy import select

from ods_app import estado
from ods_core.banco.acesso import ErroAcesso
from ods_core.banco.modelos import Ciclo, Programa
from ods_core.banco.pendencias import (
    aceitar_excecao,
    corrigir_codigo,
    listar_pendencias,
    reabrir_para_resposta_conjunta,
)

ORIENTACAO = {
    "gestor_efetivo": "Defina o gestor efetivo do programa no cadastro (página Ciclos e "
    "cadastros) e processe de novo.",
    "dominio": "A resposta tem valores vazios ou irreconhecíveis: peça ao gestor que reenvie "
    "(ou corrija e reimporte o arquivo).",
}


def _executar(acao) -> None:
    erro = None
    with estado.sessao() as s:
        try:
            acao(s, s.get(Ciclo, st.session_state["ciclo_pend"]), estado.usuario_logado(s))
        except (ValueError, ErroAcesso) as e:
            erro = str(e)
    if erro:
        st.error(erro)
    else:
        st.success("Resolução registrada. Ela vale a partir do próximo processamento.")
        st.rerun()


def pagina() -> None:
    st.title("Pendências")
    with estado.sessao() as s:
        estado.exigir_pagina(s, "resolver_pendencias")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Crie um ciclo primeiro.")
            return
        st.session_state["ciclo_pend"] = ciclo.id
        tabela = listar_pendencias(s, ciclo)
        codigos = [
            (p.codigo, p.nome)
            for p in s.scalars(
                select(Programa).where(Programa.ciclo_id == ciclo.id).order_by(Programa.codigo)
            )
        ]
    if tabela.empty:
        st.info("Nenhuma pendência no último processamento (ou o ciclo ainda não foi processado).")
        return
    abertas = tabela[tabela["status"] == "aberta"]
    st.caption(f"{len(abertas)} aberta(s) de {len(tabela)} no último processamento.")
    for linha in abertas.itertuples(index=False):
        titulo = linha.programa or linha.texto_programa or "(sem programa)"
        with st.expander(f"⚠️ {estado.md(titulo)} — {linha.regra}", expanded=True):
            st.write(estado.md(linha.detalhe))
            if linha.texto_programa:
                st.caption(f"Como veio no arquivo: {estado.md(linha.texto_programa)}")
            oid = int(linha.id)
            if linha.regra == "codigo":
                escolha = st.selectbox(
                    "Programa correto",
                    [c for c, _ in codigos],
                    index=None,
                    key=f"cod_{oid}",
                    format_func=lambda c: f"{c} – {dict(codigos)[c]}",
                )
                if escolha and st.button("Associar a este programa", key=f"bcod_{oid}"):
                    _executar(
                        lambda s, c, u, t=linha.texto_programa, e=escolha, i=oid: corrigir_codigo(
                            s, c, t, e, u, i
                        )
                    )
            elif linha.regra == "concordancia_baixa":
                col1, col2 = st.columns(2)
                if col1.button("Reabrir para resposta conjunta", key=f"reab_{oid}", type="primary"):
                    _executar(
                        lambda s, c, u, p=linha.programa, i=oid: reabrir_para_resposta_conjunta(
                            s, c, p, u, i
                        )
                    )
                just = col2.text_area("Justificativa da exceção (obrigatória)", key=f"just_{oid}")
                if col2.button("Seguir sem reenvio (exceção)", key=f"exc_{oid}"):
                    _executar(
                        lambda s, c, u, p=linha.programa, j=just, i=oid: aceitar_excecao(
                            s, c, p, j, u, i
                        )
                    )
            else:
                st.info(ORIENTACAO.get(linha.regra, "Resolva na origem e processe de novo."))
    resolvidas = tabela[tabela["status"] != "aberta"]
    if not resolvidas.empty:
        st.subheader("Já resolvidas")
        st.dataframe(
            resolvidas[["programa", "regra", "status", "detalhe"]],
            hide_index=True,
            use_container_width=True,
        )
