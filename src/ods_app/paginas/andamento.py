import io

import streamlit as st

from ods_app import estado
from ods_core.banco.coleta import andamento


def pagina() -> None:
    with estado.sessao() as s:
        estado.exigir_pagina(s, "ver_andamento")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Nenhum ciclo cadastrado.")
            return
        tabela = andamento(s, ciclo)
        ano, situacao, prazo = ciclo.ano, estado.ESTADOS[ciclo.estado], ciclo.prazo_coleta
    st.title(f"Andamento da coleta — {ano}")
    st.caption(f"{situacao}" + (f" · prazo {prazo:%d/%m/%Y}" if prazo else ""))
    if tabela.empty:
        st.info("Nenhum programa cadastrado neste ciclo.")
        return
    contagem = tabela["situacao"].value_counts()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Programas", tabela["programa"].nunique())
    c2.metric("Enviados", int(contagem.get("enviado", 0)))
    c3.metric("Em rascunho", int(contagem.get("rascunho", 0)))
    c4.metric("Não iniciados", int(contagem.get("não iniciado", 0)))
    filtro = st.multiselect(
        "Situação",
        ["não iniciado", "rascunho", "enviado"],
        default=["não iniciado", "rascunho", "enviado"],
    )
    vista = tabela[tabela["situacao"].isin(filtro)].rename(
        columns={
            "programa": "Código",
            "nome": "Programa",
            "gestor": "Gestor",
            "efetivo": "Efetivo",
            "situacao": "Situação",
            "enviado_em": "Enviado em",
            "reaberto": "Reaberto",
        }
    )
    st.dataframe(vista, hide_index=True, use_container_width=True)
    buffer = io.BytesIO()
    tabela.to_excel(buffer, index=False)
    st.download_button("Baixar em Excel", buffer.getvalue(), f"andamento_{ano}.xlsx")
