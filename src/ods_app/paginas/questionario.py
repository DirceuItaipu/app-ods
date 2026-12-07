"""Questionário do gestor (§6.2): uma aba por ODS, critério do nível escolhido."""

import streamlit as st

from ods_app import estado, marca
from ods_core.banco.acesso import ErroAcesso
from ods_core.banco.coleta import (
    ErroColeta,
    coleta_aberta,
    programas_do_gestor,
    questionario,
    resposta_atual,
    salvar_resposta,
    todas_nao_se_aplica,
)
from ods_core.banco.pendencias import avisos_do_gestor
from ods_core.constantes import CATEGORIAS, NAO_SE_APLICA


def _chave(programa_id: int, meta: str) -> str:
    return f"resp_{programa_id}_{meta}"


def pagina() -> None:
    with estado.sessao() as s:
        usuario = estado.exigir_pagina(s, "responder")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Nenhum ciclo cadastrado.")
            return
        programas = [(p.id, p.codigo, p.nome) for p in programas_do_gestor(s, ciclo, usuario)]
        avisos = avisos_do_gestor(s, ciclo, usuario)
        aberta = coleta_aberta(ciclo)
        prazo = ciclo.prazo_coleta
        ano = ciclo.ano
        try:
            paginas = questionario(s, ciclo)
        except ErroColeta as e:
            st.error(str(e))
            return

    st.title(f"Questionário de aderência aos ODS — {ano}")
    for aviso in avisos:
        st.warning(estado.md(aviso))
    if not programas:
        st.info("Não há programas atribuídos a você neste ciclo.")
        return
    if not aberta:
        st.info(
            "A coleta não está aberta (ou o prazo terminou). "
            "As respostas aparecem só para consulta."
        )
    elif prazo:
        st.caption(
            f"Prazo para envio: {prazo:%d/%m/%Y}. Você pode salvar e voltar depois; "
            "vale sempre o último envio."
        )

    ids = [p[0] for p in programas]
    pid = st.selectbox(
        "Programa / ação",
        ids,
        format_func=lambda i: next(f"{c} – {n}" for x, c, n in programas if x == i),
    )
    codigo = next(c for x, c, _ in programas if x == pid)

    # Carrega a resposta salva uma vez por programa
    with estado.sessao() as s:
        usuario = estado.usuario_logado(s)
        ciclo = estado.ciclo_atual(s)
        from ods_core.banco.modelos import Programa

        programa = s.get(Programa, pid)
        atual = resposta_atual(s, ciclo, programa, usuario)
        salvos = {i.meta_codigo: i.valor for i in atual.itens} if atual else {}
        situacao = (
            None
            if atual is None
            else "Rascunho salvo"
            if atual.status == "rascunho"
            else f"Enviado em {atual.enviado_em:%d/%m/%Y %H:%M}"
        )
    # As respostas de cada programa ficam guardadas numa chave própria: o Streamlit apaga os
    # valores dos botões de um programa quando ele sai da tela (troca no seletor), e sem
    # esta cópia a tela voltaria vazia — e "Salvar rascunho" gravaria o vazio.
    guardadas = st.session_state.setdefault(f"respostas_{pid}", dict(salvos))
    for meta, valor in guardadas.items():
        if valor and _chave(pid, meta) not in st.session_state:
            st.session_state[_chave(pid, meta)] = valor
    if situacao:
        st.caption(situacao)

    metas = [m.codigo for p in paginas for m in p.metas]
    respondidas = sum(1 for m in metas if st.session_state.get(_chave(pid, m)))
    st.progress(respondidas / len(metas), text=f"{respondidas} de {len(metas)} metas respondidas")

    abas = st.tabs([f"ODS {p.ods}" for p in paginas])
    for aba, p in zip(abas, paginas, strict=True):
        with aba:
            icone, titulo = st.columns([1, 11], vertical_alignment="center")
            icone.image(str(marca.arquivo_icone(p.ods)), width=88)
            titulo.subheader(f"{p.ods}. {p.nome}")
            titulo.caption(
                f"{estado.md(p.descricao)} · [Indicadores na plataforma ODS Brasil]({p.url})"
            )
            for m in p.metas:
                st.markdown(f"**{m.codigo}** — {estado.md(m.texto)}")
                if m.nota:
                    st.caption(estado.md(m.nota))
                escolha = st.radio(
                    f"Aderência à meta {m.codigo}",
                    CATEGORIAS,
                    index=None,
                    horizontal=True,
                    key=_chave(pid, m.codigo),
                    disabled=not aberta,
                    label_visibility="collapsed",
                )
                if escolha and m.criterios.get(escolha):
                    st.info(f"**{escolha}:** {estado.md(m.criterios[escolha])}")
                st.divider()

    respostas = {m: st.session_state.get(_chave(pid, m)) for m in metas}
    guardadas.update(respostas)
    if not aberta:
        return
    completas = {m: v for m, v in respostas.items() if v}
    confirmar_na = True
    if len(completas) == len(metas) and todas_nao_se_aplica(completas):
        confirmar_na = st.checkbox(
            f'Confirmo que **nenhuma** meta se aplica ao programa (todas "{NAO_SE_APLICA}"). '
            "Esta resposta será descartada do resultado."
        )
    col1, col2 = st.columns(2)
    salvar = col1.button("Salvar rascunho", use_container_width=True)
    enviar = col2.button(
        "Enviar respostas",
        type="primary",
        use_container_width=True,
        disabled=len(completas) < len(metas) or not confirmar_na,
    )
    if len(completas) < len(metas):
        col2.caption("Responda todas as metas para enviar.")
    if salvar or enviar:
        erro = None
        with estado.sessao() as s:
            from ods_core.banco.modelos import Programa

            try:
                salvar_resposta(
                    s,
                    estado.ciclo_atual(s),
                    s.get(Programa, pid),
                    estado.usuario_logado(s),
                    respostas,
                    enviar=enviar,
                )
            except (ErroColeta, ErroAcesso) as e:
                erro = str(e)
        if erro:
            st.error(erro)
        else:
            st.success(
                f"Respostas do programa {codigo} enviadas. Obrigado!"
                if enviar
                else "Rascunho salvo."
            )
