"""Ciclos e cadastros (§4, §6.1)."""

import io
import os
import tempfile
from datetime import date
from pathlib import Path

import streamlit as st
from sqlalchemy import select

from ods_app import estado
from ods_core.banco.acesso import ErroAcesso
from ods_core.banco.cadastros import (
    TRANSICOES,
    ErroCadastro,
    copiar_ciclo,
    criar_ciclo,
    exportar_cadastro_excel,
    importar_cadastro_excel,
    mudar_estado,
)
from ods_core.banco.exclusao import (
    ErroExclusao,
    excluir_ciclo,
    exige_justificativa,
    resumo_do_ciclo,
)
from ods_core.banco.modelos import CriterioPadrao, Programa, RefVersao
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.referencia import base_padrao


def _garantir_referencias(s, org, usuario) -> int:
    """Importa a base ODS Brasil e os critérios de fábrica se ainda não existirem."""
    versao = s.scalar(select(RefVersao).order_by(RefVersao.id.desc()))
    if versao is None:
        versao = importar_base_referencia(s, base_padrao(), usuario.id)
    if s.scalar(select(CriterioPadrao).where(CriterioPadrao.organizacao_id == org.id)) is None:
        importar_criterios_padrao(s, org, usuario.id)
    return versao.id


#: Pasta do backup automático feito antes de excluir um ciclo (no Docker: /app/backups).
PASTA_BACKUP = os.environ.get("ODS_PASTA_BACKUP", "backups")


def _excluir(ciclo_id: int, ano: int) -> None:
    """Seção para apagar o ciclo selecionado (com backup automático antes)."""
    with estado.sessao() as s:
        from ods_core.banco.modelos import Ciclo

        c = s.get(Ciclo, ciclo_id)
        resumo, justificar = resumo_do_ciclo(s, c), exige_justificativa(c)
    with st.expander(f"🗑️ Excluir o ciclo {ano}"):
        st.warning(
            f"Apaga o ciclo {ano} e **tudo** o que pertence a ele: {resumo['programas']} "
            f"programa(s), {resumo['unidades']} unidade(s), {resumo['respostas']} resposta(s) e "
            f"{resumo['processamentos']} processamento(s), com resultados, revisões e links. "
            "Usuários e a base ODS ficam. Antes de apagar, o app faz um **backup** do banco "
            "(pasta `backups/`), que permite desfazer pela restauração do guia de instalação."
        )
        with st.form(f"excluir_{ciclo_id}"):
            justificativa = st.text_area(
                "Justificativa"
                + (" (obrigatória: ciclo publicado)" if justificar else " (opcional)")
            )
            digitado = st.text_input(f"Para confirmar, digite o ano do ciclo ({ano})")
            confirmar = st.form_submit_button("Excluir definitivamente", type="primary")
        if confirmar:
            erro = copia = None
            with estado.sessao() as s:
                from ods_core.banco.modelos import Ciclo

                try:
                    r = excluir_ciclo(
                        s, s.get(Ciclo, ciclo_id), estado.usuario_logado(s), digitado,
                        justificativa, PASTA_BACKUP,
                    )  # fmt: skip
                    copia = r["backup"]
                except (ErroExclusao, ErroAcesso) as e:
                    erro = str(e)
                    s.rollback()
            if erro:
                st.error(erro)
                return
            st.session_state.pop("ciclo_id", None)
            st.session_state["aviso_ciclos"] = f"Ciclo {ano} excluído." + (
                f" Backup: {copia.name}" if copia else ""
            )
            st.rerun()


def pagina() -> None:
    st.title("Ciclos e cadastros")
    if aviso := st.session_state.pop("aviso_ciclos", None):
        st.success(aviso)
    with estado.sessao() as s:
        estado.exigir_pagina(s, "gerenciar_ciclo")
        ciclos = [(c.id, c.ano, c.estado, c.prazo_coleta) for c in estado.ciclos(s)]
        ciclo = estado.ciclo_atual(s)

    with st.expander("Novo ciclo", expanded=not ciclos):
        with st.form("novo_ciclo"):
            ano = st.number_input("Ano", 2020, 2100, date.today().year)
            prazo = st.date_input("Prazo da coleta", value=None, format="DD/MM/YYYY")
            origem = st.selectbox(
                "Copiar estrutura, programas e gestores de",
                [None] + [c[0] for c in ciclos],
                format_func=lambda i: (
                    "— nenhum (ciclo vazio) —"
                    if i is None
                    else str(next(c[1] for c in ciclos if c[0] == i))
                ),
            )
            criar = st.form_submit_button("Criar ciclo", type="primary")
        if criar:
            try:
                with estado.sessao() as s:
                    u, o = estado.usuario_logado(s), estado.organizacao(s)
                    versao_id = _garantir_referencias(s, o, u)
                    if origem:
                        from ods_core.banco.modelos import Ciclo

                        novo = copiar_ciclo(s, s.get(Ciclo, origem), int(ano), u.id)
                    else:
                        novo = criar_ciclo(s, o, int(ano), ref_versao_id=versao_id, usuario_id=u.id)
                    novo.prazo_coleta, novo.ref_versao_id = prazo, novo.ref_versao_id or versao_id
                    st.session_state["ciclo_id"] = novo.id
                st.rerun()
            except Exception as e:  # noqa: BLE001 - mostra o motivo ao administrador
                st.error(f"Não foi possível criar o ciclo: {e}")

    if ciclo is None:
        return
    with estado.sessao() as s:
        from sqlalchemy import func

        from ods_core.banco.modelos import Ciclo, Processamento

        linhas = []
        for c in s.scalars(
            select(Ciclo)
            .where(Ciclo.organizacao_id == ciclo.organizacao_id)
            .order_by(Ciclo.ano.desc())
        ):
            n, ult = s.execute(
                select(func.count(Processamento.id), func.max(Processamento.executado_em)).where(
                    Processamento.ciclo_id == c.id
                )
            ).one()
            linhas.append(
                {
                    "Ano": c.ano,
                    "Situação": estado.ESTADOS[c.estado],
                    "Processamentos": n,
                    "Último processamento": f"{ult:%d/%m/%Y %H:%M}" if ult else "—",
                    "Publicado": "sim" if c.processamento_publicado_id else "não",
                    "Origem": "histórico (reprocessado)"
                    if c.parametros.get("historico")
                    else "demonstração"
                    if c.parametros.get("demonstracao")
                    else "coleta no app",
                }
            )
    st.markdown(
        "**Ciclos da organização** — para trabalhar em outro ciclo, escolha-o no "
        "seletor **Ciclo** da barra lateral."
    )
    st.dataframe(linhas, hide_index=True, use_container_width=True)
    st.subheader(f"Ciclo {ciclo.ano} — {estado.ESTADOS[ciclo.estado]}")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Situação do ciclo**")
        for proximo in sorted(TRANSICOES[ciclo.estado]):
            if st.button(f"Passar para: {estado.ESTADOS[proximo]}", key=f"est_{proximo}"):
                erro = None
                with estado.sessao() as s:
                    from ods_core.banco.modelos import Ciclo

                    try:
                        mudar_estado(
                            s, s.get(Ciclo, ciclo.id), proximo, estado.usuario_logado(s).id
                        )
                    except ErroCadastro as e:
                        erro = str(e)
                st.error(erro) if erro else st.rerun()
        novo_prazo = st.date_input(
            "Prazo da coleta", value=ciclo.prazo_coleta, format="DD/MM/YYYY", key="prazo_atual"
        )
        if novo_prazo != ciclo.prazo_coleta and st.button("Salvar prazo"):
            with estado.sessao() as s:
                from ods_core.banco.auditoria import registrar
                from ods_core.banco.modelos import Ciclo

                c = s.get(Ciclo, ciclo.id)
                registrar(
                    s,
                    "alterar_prazo",
                    "ciclo",
                    c.id,
                    estado.usuario_logado(s).id,
                    de=str(c.prazo_coleta),
                    para=str(novo_prazo),
                )
                c.prazo_coleta = novo_prazo
            st.rerun()
    with col2:
        st.markdown("**Cadastro em Excel** (estrutura, gestores e programas)")
        with estado.sessao() as s:
            from ods_core.banco.modelos import Ciclo

            buffer = io.BytesIO()
            exportar_cadastro_excel(s, s.get(Ciclo, ciclo.id), buffer)
        st.download_button(
            "Baixar cadastro atual / modelo", buffer.getvalue(), f"cadastro_{ciclo.ano}.xlsx"
        )
        arquivo = st.file_uploader("Enviar cadastro preenchido", type=["xlsx"], key="cad_upload")
        if arquivo and st.button("Importar cadastro", type="primary"):
            with tempfile.TemporaryDirectory() as tmp:
                caminho = Path(tmp) / "cadastro.xlsx"
                caminho.write_bytes(arquivo.getvalue())
                with estado.sessao() as s:
                    from ods_core.banco.modelos import Ciclo

                    rel = importar_cadastro_excel(
                        s, s.get(Ciclo, ciclo.id), caminho, estado.usuario_logado(s).id
                    )
                    if not rel.ok:
                        s.rollback()
            if rel.ok:
                st.success(
                    f"Importados: {rel.unidades} unidades, {rel.gestores} gestores, "
                    f"{rel.programas} programas."
                )
            else:
                st.error("Arquivo recusado. Nada foi gravado. Corrija e envie de novo:")
                for e in rel.erros:
                    st.write(f"- {estado.md(e)}")

    with estado.sessao() as s:
        progs = s.scalars(
            select(Programa).where(Programa.ciclo_id == ciclo.id).order_by(Programa.codigo)
        ).all()
        linhas = [
            {
                "Código": p.codigo,
                "Programa": p.nome,
                "Unidade": p.unidade.sigla if p.unidade else "",
                "Gestor efetivo": p.gestor_efetivo.nome if p.gestor_efetivo else "",
                "Respondentes": ", ".join(u.nome for u in p.respondentes),
                "Orçamento oficial": float(p.orcamento_oficial) if p.orcamento_oficial else None,
                "Ativo": p.ativo,
            }
            for p in progs
        ]
    st.markdown(f"**Programas do ciclo** ({len(linhas)})")
    if linhas:
        st.dataframe(linhas, hide_index=True, use_container_width=True)
    else:
        st.caption("Nenhum programa. Baixe o modelo acima, preencha e importe.")
    st.divider()
    _excluir(ciclo.id, ciclo.ano)
