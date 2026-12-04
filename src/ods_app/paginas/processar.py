"""Processamento do ciclo: limpeza → concordância → significância → classificação."""

import streamlit as st

from ods_app import estado
from ods_core.banco.modelos import Ciclo
from ods_core.banco.resultados import processar_ciclo

SITUACOES = {
    "incluido": "Incluídos",
    "excluido_nao_significativo": "Excluídos (não significativos)",
    "pendente": "Pendentes",
}


def pagina() -> None:
    st.title("Processar ciclo")
    with estado.sessao() as s:
        estado.exigir_pagina(s, "processar")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Crie um ciclo primeiro.")
            return
        cid, ano, situacao = ciclo.id, ciclo.ano, estado.ESTADOS[ciclo.estado]
    st.write(
        f"Ciclo **{ano}** ({situacao}). O processamento usa as respostas enviadas, o cadastro "
        "e as resoluções de pendências já registradas. Pode ser repetido quantas vezes "
        "for preciso; cada execução fica registrada com os parâmetros usados."
    )
    if st.button("Processar agora", type="primary"):
        with st.spinner("Processando (limpeza, concordância, Monte Carlo, ANACOR, clusterização)…"):
            erro = None
            with estado.sessao() as s:
                try:
                    proc, resultado = processar_ciclo(
                        s, s.get(Ciclo, cid), usuario_id=estado.usuario_logado(s).id
                    )
                    st.session_state["ultimo_resultado"] = {
                        "id": proc.id,
                        "situacao": resultado.programas["situacao"].value_counts().to_dict()
                        if not resultado.programas.empty
                        else {},
                        "respostas": resultado.limpeza.respostas["situacao"]
                        .value_counts()
                        .to_dict(),
                        "ocorrencias": resultado.ocorrencias.groupby(["tipo"]).size().to_dict()
                        if not resultado.ocorrencias.empty
                        else {},
                        "rotulos": resultado.rotulos,
                    }
                except Exception as e:  # noqa: BLE001 - mostra o motivo ao administrador
                    erro = str(e)
            if erro:
                st.error(f"O processamento falhou: {erro}")
                return
    r = st.session_state.get("ultimo_resultado")
    if not r:
        return
    st.success(f"Processamento nº {r['id']} concluído.")
    cols = st.columns(3)
    for col, (chave, rotulo) in zip(cols, SITUACOES.items(), strict=True):
        col.metric(rotulo, r["situacao"].get(chave, 0))
    st.caption(
        "Respostas: "
        + ", ".join(f"{k}: {v}" for k, v in r["respostas"].items())
        + " · Ocorrências: "
        + ", ".join(f"{k}: {v}" for k, v in r["ocorrencias"].items())
    )
    if r["situacao"].get("pendente"):
        st.warning("Há programas pendentes: veja a página **Pendências**.")
    rotulos = r["rotulos"]
    if not rotulos.empty:
        st.subheader("Rótulos automáticos (prévia)")
        st.caption("Revisão, agregação, painéis e relatórios chegam na fase 5.")
        tabela = rotulos.pivot(index="codigo", columns="ods", values="rotulo")
        st.dataframe(tabela, use_container_width=True)
