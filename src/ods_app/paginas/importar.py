"""Importação de respostas: modelo Excel do app e export histórico do Cognito (§6.2)."""

import io
import tempfile
from pathlib import Path

import streamlit as st

from ods_app import estado
from ods_core.banco.coleta import ErroColeta, gerar_modelo_coleta, importar_coleta_excel
from ods_core.banco.modelos import Ciclo
from ods_core.banco.resultados import importar_coleta
from ods_core.leitura import ErroFormato, ler_export_cognito


def _salvar_temporario(arquivo, pasta: str) -> Path:
    caminho = Path(pasta) / "arquivo.xlsx"
    caminho.write_bytes(arquivo.getvalue())
    return caminho


def pagina() -> None:
    st.title("Importar respostas")
    with estado.sessao() as s:
        estado.exigir_pagina(s, "importar")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Crie um ciclo primeiro.")
            return
        cid, ano = ciclo.id, ciclo.ano

    st.subheader("Modelo Excel do app")
    st.write(
        "Alternativa ao questionário on-line: baixe o modelo (já com programas e gestores do "
        "ciclo), preencha e envie. Arquivos fora do padrão são recusados, sem gravar nada."
    )
    try:
        with estado.sessao() as s:
            buffer = io.BytesIO()
            gerar_modelo_coleta(s, s.get(Ciclo, cid), buffer)
        st.download_button(
            "Baixar modelo de coleta", buffer.getvalue(), f"modelo_coleta_{ano}.xlsx"
        )
    except ErroColeta as e:
        st.error(str(e))
    arquivo = st.file_uploader("Enviar modelo preenchido", type=["xlsx"], key="coleta_upload")
    if arquivo and st.button("Importar respostas", type="primary"):
        with tempfile.TemporaryDirectory() as tmp, estado.sessao() as s:
            rel = importar_coleta_excel(
                s, s.get(Ciclo, cid), _salvar_temporario(arquivo, tmp), estado.usuario_logado(s)
            )
        if rel.ok:
            st.success(f"{rel.respostas} resposta(s) importada(s).")
        else:
            st.error("Arquivo recusado. Nada foi gravado. Corrija e envie de novo:")
            for e in rel.erros:
                st.write(f"- {estado.md(e)}")

    st.divider()
    st.subheader("Histórico do Cognito (ciclos 2023–2024)")
    st.caption(
        "Somente para migração/reprocessamento dos ciclos antigos (§6.2). As regras de "
        "limpeza tratam duplicidades, códigos inválidos e nomes fora do padrão."
    )
    antigo = st.file_uploader("Export do Cognito (.xlsx)", type=["xlsx"], key="cognito_upload")
    if antigo and st.button("Importar export do Cognito"):
        erro = None
        with tempfile.TemporaryDirectory() as tmp:
            try:
                coleta = ler_export_cognito(_salvar_temporario(antigo, tmp))
            except ErroFormato as e:
                erro = str(e)
        if erro:
            st.error(f"Arquivo fora do formato do Cognito: {erro}")
            return
        with estado.sessao() as s:
            respostas = importar_coleta(
                s, s.get(Ciclo, cid), coleta, "cognito", estado.usuario_logado(s).id
            )
        st.success(f"{len(respostas)} resposta(s) importada(s) do Cognito.")
