"""Revisão final dos rótulos (§6.7), agregação (§6.8) e publicação."""

import streamlit as st
from sqlalchemy import select

from ods_app import estado
from ods_core.agregacao import ROTULOS
from ods_core.banco.acesso import ErroAcesso
from ods_core.banco.agregacao import (
    METODOS,
    agregar_processamento,
    publicar,
    revisar_rotulo_unidade,
    rotulos_dos_programas,
    tabela_niveis,
)
from ods_core.banco.cadastros import ErroCadastro, mudar_estado
from ods_core.banco.modelos import Ciclo, Processamento, Programa
from ods_core.banco.resultados import revisar_rotulo

NOME_METODO = {
    "rotulos_filhos": "Rótulos dos filhos (padrão, continuidade 2023/2024)",
    "respostas": "Respostas dos programas (alternativo)",
}


def _editor(df, chave: str):
    """Tabela editável: só 'novo rótulo' e 'justificativa' podem ser alterados."""
    return st.data_editor(
        df,
        key=chave,
        hide_index=True,
        use_container_width=True,
        disabled=[c for c in df.columns if c not in ("novo_rotulo", "justificativa")],
        column_config={
            "novo_rotulo": st.column_config.SelectboxColumn("Novo rótulo", options=list(ROTULOS)),
            "justificativa": st.column_config.TextColumn("Justificativa (obrigatória)"),
        },
    )


def pagina() -> None:
    st.title("Revisão e publicação")
    with estado.sessao() as s:
        estado.exigir_pagina(s, "revisar")
        ciclo = estado.ciclo_atual(s)
        proc = ciclo and s.scalar(
            select(Processamento)
            .where(Processamento.ciclo_id == ciclo.id)
            .order_by(Processamento.id.desc())
        )
        if proc is None:
            st.info("Processe o ciclo primeiro (página **Processar**).")
            return
        cid, pid, estado_ciclo = ciclo.id, proc.id, ciclo.estado
        publicado = ciclo.processamento_publicado_id
        programas = {
            p.codigo: p.nome
            for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
        }
        rot = rotulos_dos_programas(s, proc)
        niveis = tabela_niveis(s, proc)
    st.caption(
        f"Processamento nº {pid} · ciclo {estado.ESTADOS[estado_ciclo]}"
        + (f" · publicado: nº {publicado}" if publicado else " · nada publicado")
    )

    # 1. Agregação --------------------------------------------------------------
    st.subheader("1. Agregação por nível")
    metodo = st.radio("Método", METODOS, format_func=NOME_METODO.get, horizontal=False)
    if st.button("Calcular / recalcular agregação"):
        with estado.sessao() as s:
            n = agregar_processamento(
                s, s.get(Processamento, pid), metodo, estado.usuario_logado(s).id
            )
        st.success(f"{n} nível(is) agregado(s). Revisões anteriores foram preservadas.")
        st.rerun()
    st.caption(
        "Recalcule depois de revisar rótulos de programas: a agregação usa os rótulos revisados."
    )

    # 2. Revisão de programas ------------------------------------------------------
    st.subheader("2. Revisar rótulos de programas")
    if rot.empty:
        st.info("Nenhum programa incluído neste processamento.")
    else:
        codigo = st.selectbox(
            "Programa",
            sorted(rot["codigo"].unique()),
            format_func=lambda c: f"{c} – {programas.get(c, '')}",
        )
        df = rot[rot["codigo"] == codigo][["ods", "rotulo_auto", "rotulo"]].rename(
            columns={"rotulo_auto": "automático", "rotulo": "atual"}
        )
        df = df.assign(novo_rotulo=None, justificativa="")
        editado = _editor(df, f"rev_prog_{pid}_{codigo}")
        if st.button("Salvar revisões do programa"):
            _salvar(
                editado,
                lambda s, linha, u: revisar_rotulo(
                    s,
                    pid,
                    codigo,
                    int(linha["ods"]),
                    linha["novo_rotulo"],
                    linha["justificativa"],
                    u.id,
                ),
            )

    # 3. Revisão de níveis -----------------------------------------------------------
    st.subheader("3. Revisar rótulos agregados")
    if niveis.empty:
        st.info("Calcule a agregação primeiro.")
    else:
        siglas = list(dict.fromkeys(niveis.sort_values("nivel")["sigla"]))
        sigla = st.selectbox(
            "Nível",
            siglas,
            format_func=lambda x: next(
                f"{r.nivel}: {r.sigla} – {r.nome}" for r in niveis.itertuples() if r.sigla == x
            ),
        )
        df = niveis[niveis["sigla"] == sigla][
            ["id", "ods", "rotulo_auto", "rotulo", "regra", "n_filhos"]
        ].rename(columns={"rotulo_auto": "automático", "rotulo": "atual"})
        df = df.assign(novo_rotulo=None, justificativa="")
        editado = _editor(df, f"rev_niv_{pid}_{sigla}")
        if st.button("Salvar revisões do nível"):
            _salvar(
                editado,
                lambda s, linha, u: revisar_rotulo_unidade(
                    s, int(linha["id"]), linha["novo_rotulo"], linha["justificativa"], u
                ),
            )

    # 4. Publicação ---------------------------------------------------------------------
    st.subheader("4. Publicar")
    st.write(
        "Publicar torna este processamento visível para gerência, leitores e gestores "
        "(cada gestor vê só os próprios programas)."
    )
    if estado_ciclo not in ("em_revisao", "publicado"):
        st.info(
            f"O ciclo está em **{estado.ESTADOS[estado_ciclo]}**. Para publicar, leve-o até "
            "**Em revisão** (coleta fechada → em processamento → em revisão)."
        )
        if st.button("Avançar o ciclo até 'Em revisão'"):
            erro = None
            with estado.sessao() as s:
                c, u = s.get(Ciclo, cid), estado.usuario_logado(s)
                try:
                    for passo in ("coleta_fechada", "em_processamento", "em_revisao"):
                        if c.estado != "em_revisao" and passo != c.estado:
                            mudar_estado(s, c, passo, u.id)
                except ErroCadastro as e:
                    erro = str(e)
            st.error(erro) if erro else st.rerun()
    else:
        confirmar = st.checkbox(f"Confirmo a publicação do processamento nº {pid}.")
        if st.button("Publicar", type="primary", disabled=not confirmar):
            with estado.sessao() as s:
                publicar(s, s.get(Ciclo, cid), s.get(Processamento, pid), estado.usuario_logado(s))
            st.success("Resultados publicados.")
            st.rerun()


def _salvar(editado, acao) -> None:
    mudancas = editado[editado["novo_rotulo"].notna()]
    if mudancas.empty:
        st.info("Nenhuma alteração marcada.")
        return
    erros = []
    with estado.sessao() as s:
        u = estado.usuario_logado(s)
        for _, linha in mudancas.iterrows():
            try:
                acao(s, linha, u)
            except (ValueError, ErroAcesso) as e:
                erros.append(f"ODS {linha['ods']}: {e}")
        if erros:
            s.rollback()
    if erros:
        st.error("Nada foi gravado. " + " ".join(erros))
    else:
        st.success(f"{len(mudancas)} revisão(ões) registrada(s), com justificativa.")
        st.rerun()
