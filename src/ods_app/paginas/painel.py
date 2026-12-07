"""Painel de resultados (§6.9), filtrado por perfil.

Administrador: último processamento. Gerência e leitor: o publicado. Gestor: o publicado,
apenas dos próprios programas.
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import select

from ods_app import estado
from ods_core.banco.agregacao import (
    orcamento_por_rotulo,
    processamento_visivel,
    rotulos_dos_programas,
    tabela_niveis,
)
from ods_core.banco.exportacao import csv_zip, excel, power_bi
from ods_core.banco.modelos import Artefato, Programa, ProgramaProcessado
from ods_core.banco.relatorio import docx_para_pdf, gerar_docx, libreoffice
from ods_core.graficos import CORES, dendrograma, mapa_perceptual

ORDEM = ["Alta", "Média", "Baixa", "Não aderente"]
SITUACAO = {
    "incluido": "Incluído",
    "excluido_nao_significativo": "Excluído (não significativo)",
    "pendente": "Pendente",
}


#: Tamanho máximo do nome no eixo do mapa (o nome completo aparece ao passar o mouse).
NOME_MAXIMO = 50


def encurtar(texto: str, limite: int = NOME_MAXIMO) -> str:
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip() + "…"


def _matriz(df: pd.DataFrame, linhas: str, titulo: str) -> go.Figure:
    """Mapa rótulo × ODS (cores fixas por rótulo). Nomes longos são encurtados no eixo."""
    largo = df.pivot(index=linhas, columns="ods", values="rotulo")
    z = largo.map(lambda r: ORDEM.index(r) if r in ORDEM else None)
    nomes = [str(n) for n in largo.index]
    posicoes = list(range(len(nomes)))  # posições, para nomes encurtados iguais não se fundirem
    escala = []
    for i, r in enumerate(ORDEM):
        escala += [(i / 4, CORES[r]), ((i + 1) / 4, CORES[r])]
    fig = go.Figure(
        go.Heatmap(
            z=z.to_numpy(),
            x=[f"ODS {c}" for c in largo.columns],
            y=posicoes,
            text=largo.to_numpy(),
            customdata=[[n] * largo.shape[1] for n in nomes],
            hovertemplate="%{customdata} · %{x}: %{text}<extra></extra>",
            colorscale=escala,
            zmin=-0.5,
            zmax=3.5,
            showscale=False,
            xgap=2,
            ygap=2,
        )
    )
    fig.update_layout(
        title=titulo,
        height=max(260, 26 * len(largo) + 120),
        yaxis={
            "autorange": "reversed",
            "tickmode": "array",
            "tickvals": posicoes,
            "ticktext": [encurtar(n) for n in nomes],
        },
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
    )
    return fig


def _legenda() -> None:
    st.caption(
        " · ".join(f"<span style='color:{CORES[r]}'>■</span> {r}" for r in ORDEM),
        unsafe_allow_html=True,
    )


def pagina() -> None:
    with estado.sessao() as s:
        usuario = estado.exigir_pagina(s, "ver_resultados")
        ciclo = estado.ciclo_atual(s)
        if ciclo is None:
            st.info("Nenhum ciclo cadastrado.")
            return
        proc = processamento_visivel(s, ciclo, usuario)
        perfil = usuario.perfil
        st.title(f"Resultados — {ciclo.ano}")
        if proc is None:
            st.info("Ainda não há resultados publicados para este ciclo.")
            return
        publicado = ciclo.processamento_publicado_id == proc.id
        programas = {
            p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
        }
        meus = {c for c, p in programas.items() if usuario in p.respondentes}
        nomes = {c: p.nome for c, p in programas.items()}
        unidade = {c: (p.unidade.sigla if p.unidade else "—") for c, p in programas.items()}
        orc = {c: float(p.orcamento_oficial or 0) for c, p in programas.items()}
        rot = rotulos_dos_programas(s, proc)
        situ = pd.DataFrame(
            [
                {"codigo": pp.programa_codigo, "situacao": pp.situacao, "k": pp.k}
                for pp in s.scalars(
                    select(ProgramaProcessado).where(ProgramaProcessado.processamento_id == proc.id)
                )
            ]
        )
        niveis = tabela_niveis(s, proc) if perfil != "gestor" else pd.DataFrame()
        artefatos = {
            a.programa_codigo: a.conteudo
            for a in s.scalars(
                select(Artefato).where(
                    Artefato.processamento_id == proc.id, Artefato.tipo == "classificacao"
                )
            )
        }
        orcamento = orcamento_por_rotulo(s, proc) if perfil != "gestor" else pd.DataFrame()
        proc_id, executado, ano = proc.id, proc.executado_em, ciclo.ano

    st.caption(
        ("Resultado publicado" if publicado else "Prévia (não publicada)")
        + f" · processamento nº {proc_id} de {executado:%d/%m/%Y %H:%M}"
    )
    if perfil == "gestor":
        rot = rot[rot["codigo"].isin(meus)]
        situ = situ[situ["codigo"].isin(meus)] if not situ.empty else situ
    rot = rot.assign(programa=rot["codigo"].map(lambda c: f"{c} – {nomes.get(c, '')}"))

    if perfil != "gestor" and not situ.empty:
        cont = situ["situacao"].value_counts()
        cols = st.columns(3)
        for col, (k, v) in zip(cols, SITUACAO.items(), strict=True):
            col.metric(v, int(cont.get(k, 0)))

    abas = ["Programas"] if perfil == "gestor" else ["Níveis", "Programas", "Orçamento"]
    if perfil in ("administrador", "gerencia"):
        abas.append("Exportar")
    guias = dict(zip(abas, st.tabs(abas), strict=True))

    if "Níveis" in guias:
        with guias["Níveis"]:
            if niveis.empty:
                st.info("A agregação ainda não foi calculada (página **Revisão e publicação**).")
            else:
                tipos = list(
                    dict.fromkeys(["Organização", *sorted(set(niveis["nivel"]) - {"Organização"})])
                )
                tipo = st.radio("Nível", tipos, horizontal=True)
                parte = niveis[niveis["nivel"] == tipo].assign(
                    entidade=lambda d: d["sigla"] + " – " + d["nome"]
                )
                st.plotly_chart(
                    _matriz(parte, "entidade", f"Aderência por ODS — {tipo}"),
                    use_container_width=True,
                )
                _legenda()
                if parte["revisado"].any():
                    st.caption("Há rótulos revisados pelo administrador neste nível.")

    with guias["Programas"]:
        if rot.empty:
            st.info("Nenhum programa com resultado" + (" seu" if perfil == "gestor" else "") + ".")
        else:
            st.plotly_chart(
                _matriz(rot, "programa", "Aderência por ODS — programas"), use_container_width=True
            )
            _legenda()
            escolha = st.selectbox(
                "Detalhar programa",
                sorted(rot["codigo"].unique()),
                format_func=lambda c: f"{c} – {nomes.get(c, '')}",
            )
            art = artefatos.get(escolha)
            tabela = rot[rot["codigo"] == escolha].set_index("ods")[
                ["rotulo", "rotulo_auto", "revisado"]
            ]
            tabela = tabela.assign(revisado=tabela["revisado"].map({True: "Sim", False: "Não"}))
            tabela = tabela.rename(
                columns={"rotulo": "Rótulo", "rotulo_auto": "Automático", "revisado": "Revisado"}
            )
            tabela.index = [f"ODS {o}" for o in tabela.index]
            st.dataframe(tabela.T, use_container_width=True)
            if art:
                c1, c2 = st.columns(2)
                mapa = mapa_perceptual(art, f"Mapa perceptual — {escolha}")
                dend = dendrograma(art, f"Dendrograma — {escolha}")
                if mapa:
                    c1.image(mapa)
                if dend:
                    c2.image(dend)
                if not mapa:
                    st.caption(
                        "Programa com uma só dimensão na ANACOR: sem mapa 2D nem dendrograma."
                    )

    if "Orçamento" in guias:
        with guias["Orçamento"]:
            if orcamento.empty or not orcamento["orcamento"].sum():
                st.info("Sem orçamento oficial cadastrado nos programas.")
            else:
                fig = px.bar(
                    orcamento,
                    x="ods",
                    y="participacao",
                    color="rotulo",
                    category_orders={"rotulo": ORDEM},
                    color_discrete_map=CORES,
                    labels={
                        "ods": "ODS",
                        "participacao": "Participação no orçamento",
                        "rotulo": "Rótulo",
                    },
                    title="Orçamento por rótulo em cada ODS",
                )
                fig.update_layout(yaxis_tickformat=".0%", xaxis={"dtick": 1})
                st.plotly_chart(fig, use_container_width=True)
                arvore = rot.assign(
                    orcamento=rot["codigo"].map(orc), unidade=rot["codigo"].map(unidade)
                )
                arvore = arvore[(arvore["rotulo"] != "Não aderente") & (arvore["orcamento"] > 0)]
                if not arvore.empty:
                    arvore = arvore.assign(ODS=arvore["ods"].map(lambda o: f"ODS {o}"))
                    tm = px.treemap(
                        arvore,
                        path=["ODS", "rotulo", "programa"],
                        values="orcamento",
                        color="rotulo",
                        color_discrete_map={**CORES, "(?)": "#dddddd"},
                        title="Orçamento dos programas aderentes, por ODS e rótulo",
                    )
                    st.plotly_chart(tm, use_container_width=True)
                    st.caption("O orçamento de um programa aparece em cada ODS ao qual ele adere.")

    if "Exportar" in guias:
        with guias["Exportar"]:
            anonimo = st.checkbox("Anonimizar gestores (LGPD)", value=True)
            if st.button("Preparar arquivos"):
                with estado.sessao() as s:
                    from ods_core.banco.modelos import Processamento

                    p = s.get(Processamento, proc_id)
                    with st.spinner("Gerando relatório e arquivos…"):
                        docx = gerar_docx(s, p, anonimo)
                        relatorios = {"Relatório técnico (Word)": (docx, "docx")}
                        if libreoffice():
                            relatorios["Relatório técnico (PDF)"] = (docx_para_pdf(docx), "pdf")
                    st.session_state["exportacao"] = {
                        "proc": proc_id,
                        "anonimo": anonimo,
                        "arquivos": {
                            **relatorios,
                            "Excel (resultados completos)": (excel(s, p, anonimo), "xlsx"),
                            "CSV (zip)": (csv_zip(s, p, anonimo), "zip"),
                            "Power BI — formato 2023/2024 (zip)": (power_bi(s, p, anonimo), "zip"),
                        },
                    }
            if not libreoffice():
                st.caption(
                    "O PDF do relatório é gerado na versão Docker do app (com LibreOffice). "
                    "Aqui, use o Word e salve como PDF."
                )
            pronto = st.session_state.get("exportacao")
            if pronto and pronto["proc"] == proc_id:
                st.caption(
                    "Gestores " + ("anonimizados." if pronto["anonimo"] else "identificados.")
                )
                for rotulo, (dados, ext) in pronto["arquivos"].items():
                    st.download_button(
                        rotulo,
                        dados,
                        f"resultados_{ano}_{proc_id}.{ext}",
                        on_click=_auditar_download,
                        args=(proc_id, rotulo, pronto["anonimo"]),
                    )


def _auditar_download(proc_id: int, formato: str, anonimo: bool) -> None:
    with estado.sessao() as s:
        from ods_core.banco.auditoria import registrar

        registrar(
            s,
            "exportar",
            "processamento",
            proc_id,
            st.session_state.get("usuario_id"),
            formato=formato,
            anonimizado=anonimo,
        )
