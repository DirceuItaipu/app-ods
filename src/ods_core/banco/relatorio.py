"""Relatório técnico em Word (§6.9), na estrutura do Relatório de Execução ODS.

Seções: capa, sumário, introdução, desenvolvimento metodológico (coleta, limpeza,
concordância, significância, resultado inicial), ANACOR e clusterização por unidade
(mapa perceptual, dendrograma e quadro de aderência de cada programa), agregação
por nível, visão de orçamento, revisões do administrador e anexo de parâmetros.

Tudo é gerado a partir do processamento gravado (reprodutível — §7.3). Com
``anonimizar=True`` os gestores aparecem como "Gestor 1", "Gestor 2"… (LGPD).
"""

from __future__ import annotations

import io
import shutil

# Conversão local para PDF com o LibreOffice (executável fixo, sem shell).
import subprocess  # nosec B404
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ods_core.banco.agregacao import orcamento_por_rotulo, rotulos_dos_programas, tabela_niveis
from ods_core.banco.modelos import (
    Artefato,
    Ciclo,
    Concordancia,
    Ocorrencia,
    Organizacao,
    Processamento,
    Programa,
    ProgramaProcessado,
    RefVersao,
    Resposta,
    ResultadoPrograma,
    ResultadoUnidade,
    Significancia,
    Unidade,
)
from ods_core.graficos import CORES, dendrograma, mapa_perceptual
from ods_core.limpeza import moeda

FONTE = "Arial"
SITUACAO = {
    "incluido": "Incluído",
    "excluido_nao_significativo": "Excluído (não significativo)",
    "pendente": "Pendente",
}
DECISAO = {
    "unico": "Respondente único",
    "gestor_efetivo": "Gestor efetivo (concordância ≥ corte)",
    "excecao": "Exceção justificada",
    "pendencia_reenvio": "Reenvio (concordância baixa)",
    "pendencia_gestor_efetivo": "Gestor efetivo não definido",
}
LANDIS_KOCH = [
    ("< 0", "Ruim"),
    ("0,00 – 0,20", "Fraca"),
    ("0,21 – 0,40", "Razoável"),
    ("0,41 – 0,60", "Moderada"),
    ("0,61 – 0,80", "Substancial"),
    ("0,81 – 1,00", "Quase perfeita"),
]


class _Relatorio:
    """Ajudante de formatação: títulos, tabelas e figuras numeradas."""

    def __init__(self) -> None:
        self.doc = Document()
        # Arial: existe no Word e o LibreOffice a troca pela Liberation Sans (mesmas medidas),
        # então o .docx e o PDF ficam iguais. Vale também para títulos e legendas.
        for nome in ["Normal", "Title", "List Bullet", *[f"Heading {i}" for i in range(1, 4)]]:
            estilo = self.doc.styles[nome]
            estilo.font.name = FONTE
            rpr = estilo.element.get_or_add_rPr()
            fontes = rpr.find(qn("w:rFonts"))
            if fontes is None:
                fontes = OxmlElement("w:rFonts")
                rpr.append(fontes)
            for atributo in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                fontes.set(qn(atributo), FONTE)
            for tema in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
                fontes.attrib.pop(qn(tema), None)
        self.doc.styles["Normal"].font.size = Pt(10.5)
        sec = self.doc.sections[0]
        sec.left_margin = sec.right_margin = Cm(2.5)
        sec.top_margin = sec.bottom_margin = Cm(2.2)
        self.n_fig = 0
        self.n_tab = 0
        self.titulos: list[tuple[int, str]] = []

    def titulo(self, texto: str, nivel: int = 1) -> None:
        self.doc.add_heading(texto, level=nivel)
        self.titulos.append((nivel, texto))

    def par(self, texto: str, negrito: bool = False, italico: bool = False) -> None:
        p = self.doc.add_paragraph()
        r = p.add_run(texto)
        r.bold, r.italic = negrito, italico
        p.paragraph_format.space_after = Pt(6)

    def item(self, texto: str) -> None:
        self.doc.add_paragraph(texto, style="List Bullet")

    def legenda(self, tipo: str, texto: str) -> None:
        if tipo == "Figura":
            self.n_fig += 1
            n = self.n_fig
        else:
            self.n_tab += 1
            n = self.n_tab
        p = self.doc.add_paragraph()
        r = p.add_run(f"{tipo} {n} – {texto}")
        r.italic, r.font.size = True, Pt(9)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def tabela(
        self,
        df: pd.DataFrame,
        legenda: str,
        larguras: list[float] | None = None,
        cores_rotulo: bool = False,
        fonte: float = 8.5,
    ) -> None:
        self.legenda("Tabela", legenda)
        t = self.doc.add_table(rows=1, cols=len(df.columns))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, col in enumerate(df.columns):
            cel = t.rows[0].cells[i]
            cel.text = str(col)
            _sombrear(cel, "D9E2F3")
            for r in cel.paragraphs[0].runs:
                r.bold, r.font.size = True, Pt(fonte)
        for _, linha in df.iterrows():
            cels = t.add_row().cells
            for i, v in enumerate(linha):
                texto = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
                cels[i].text = texto
                for r in cels[i].paragraphs[0].runs:
                    r.font.size = Pt(fonte)
                if cores_rotulo and texto in CORES:
                    _sombrear(cels[i], CORES[texto].lstrip("#"), claro=True)
        if larguras:
            # O LibreOffice respeita a grade da tabela; o Word, a largura das células.
            t.autofit = False
            grade = t._tbl.tblGrid
            for i, w in enumerate(larguras):
                if i < len(grade.gridCol_lst):
                    grade.gridCol_lst[i].w = Cm(w)
                for linha in t.rows:
                    linha.cells[i].width = Cm(w)
        # Tabelas curtas não se partem entre páginas (nem se separam da legenda).
        if len(t.rows) <= 25:
            self.doc.paragraphs[-1].paragraph_format.keep_with_next = True  # legenda
            for linha in t.rows[:-1]:
                for cel in linha.cells:
                    for p in cel.paragraphs:
                        p.paragraph_format.keep_with_next = True
        # Cabeçalho repetido quando a tabela continua na página seguinte.
        trpr = t.rows[0]._tr.get_or_add_trPr()
        cab = OxmlElement("w:tblHeader")
        cab.set(qn("w:val"), "true")
        trpr.append(cab)
        self.doc.add_paragraph()

    def figura(self, png: bytes | None, legenda: str, largura_cm: float = 15) -> None:
        if not png:
            return
        self.doc.add_picture(io.BytesIO(png), width=Cm(largura_cm))
        self.doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.legenda("Figura", legenda)

    def quebra(self) -> None:
        self.doc.add_page_break()


def _sombrear(celula, cor_hex: str, claro: bool = False) -> None:
    if claro:  # mistura com branco para manter o texto legível
        r, g, b = (int(cor_hex[i : i + 2], 16) for i in (0, 2, 4))
        cor_hex = "".join(f"{int(c + (255 - c) * 0.55):02X}" for c in (r, g, b))
    tc = celula._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), cor_hex)
    tc.append(sh)


def _gestores(programas: dict[str, Programa], anonimizar: bool) -> dict[str, str]:
    nomes = sorted({p.gestor_efetivo.nome for p in programas.values() if p.gestor_efetivo})
    apelido = {n: f"Gestor {i}" for i, n in enumerate(nomes, start=1)}
    return {
        c: (
            (apelido if anonimizar else {n: n for n in nomes}).get(p.gestor_efetivo.nome, "")
            if p.gestor_efetivo
            else ""
        )
        for c, p in programas.items()
    }


def gerar_docx(s: Session, proc: Processamento, anonimizar: bool = True) -> bytes:
    ciclo = s.get(Ciclo, proc.ciclo_id)
    org = s.get(Organizacao, ciclo.organizacao_id)
    programas = {
        p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
    }
    gestor = _gestores(programas, anonimizar)
    unidades = {u.id: u for u in s.scalars(select(Unidade).where(Unidade.ciclo_id == ciclo.id))}
    pp = {
        x.programa_codigo: x
        for x in s.scalars(
            select(ProgramaProcessado).where(ProgramaProcessado.processamento_id == proc.id)
        )
    }
    rot = rotulos_dos_programas(s, proc)
    artes = {
        a.programa_codigo: a.conteudo
        for a in s.scalars(
            select(Artefato).where(
                Artefato.processamento_id == proc.id, Artefato.tipo == "classificacao"
            )
        )
    }
    par = proc.parametros
    ref = s.get(RefVersao, proc.ref_versao_id) if proc.ref_versao_id else None
    n_respostas = s.scalar(
        select(func.count(Resposta.id)).where(
            Resposta.ciclo_id == ciclo.id, Resposta.status == "enviada"
        )
    )

    R = _Relatorio()
    doc = R.doc

    # --- Capa ---------------------------------------------------------------------------------
    for _ in range(5):
        doc.add_paragraph()
    for texto, tamanho, negrito in [
        ("RELATÓRIO TÉCNICO", 22, True),
        (
            "Análise de Aderência dos Programas aos Objetivos de Desenvolvimento Sustentável (ODS)",
            16,
            False,
        ),
        (f"Ciclo {ciclo.ano}", 14, False),
        ("", 12, False),
        (org.nome, 13, True),
        (f"Emitido em {date.today():%d/%m/%Y}", 10, False),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(texto)
        r.font.size, r.bold = Pt(tamanho), negrito
    publicado = ciclo.processamento_publicado_id == proc.id
    if not publicado:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run("VERSÃO PRELIMINAR — resultados ainda não publicados")
        r.bold, r.font.color.rgb = True, RGBColor(0xC0, 0x39, 0x2B)
    R.quebra()
    pos_sumario = len(doc.paragraphs)  # o sumário é inserido aqui no final
    R.quebra()

    # --- Introdução ---------------------------------------------------------------------------
    R.titulo("Introdução")
    R.par(
        "Este relatório detalha a análise de aderência dos programas e ações a cada um dos "
        "Objetivos de Desenvolvimento Sustentável (ODS), segundo as metas nacionais da "
        "Plataforma ODS Brasil. As etapas são:"
    )
    for etapa in [
        "Coleta dos dados: questionário respondido pelo gestor de cada programa/ação, uma "
        "resposta por meta (Alta, Média, Baixa ou Não se Aplica), com critérios de apoio "
        "por nível;",
        "Limpeza e tratamento: correção ou registro de inconsistências (duplicidades, códigos, "
        "nomes, orçamento), com trilha de auditoria;",
        "Análise de concordância: programas com mais de um respondente são avaliados pela "
        "concordância absoluta entre pares;",
        "Significância estatística: teste qui-quadrado (p-valor por Monte Carlo) da associação "
        "entre ODS e nível de aderência; programas não significativos são excluídos;",
        "Análise de correspondência e clusterização: mapa perceptual e agrupamento dos ODS de cada "
        "programa, que definem a aderência a cada objetivo;",
        "Agregação: consolidação dos resultados em cada nível da estrutura organizacional.",
    ]:
        R.item(etapa)

    # --- Coleta e limpeza ---------------------------------------------------------------------
    R.titulo("Desenvolvimento metodológico")
    R.titulo("Coleta dos dados", 2)
    origens = dict(
        s.execute(
            select(Resposta.origem, func.count())
            .where(Resposta.ciclo_id == ciclo.id, Resposta.status == "enviada")
            .group_by(Resposta.origem)
        ).all()
    )
    R.par(
        f"Foram consideradas {n_respostas} respostas enviadas ("
        + ", ".join(f"{v} via {k}" for k, v in origens.items())
        + f") para {len(pp)} programas/ações. "
        f"O questionário seguiu a base ODS Brasil "
        + (f"extraída em {ref.data_extracao:%d/%m/%Y}" if ref else "do ciclo")
        + ", com o texto da meta nacional e critérios de apoio para cada nível de aderência."
    )
    R.titulo("Limpeza e tratamento dos dados", 2)
    oc = pd.DataFrame(
        [
            (o.etapa, o.regra, o.tipo)
            for o in s.scalars(select(Ocorrencia).where(Ocorrencia.processamento_id == proc.id))
        ],
        columns=["Etapa", "Regra", "Tipo"],
    )
    if oc.empty:
        R.par("Nenhuma inconsistência foi encontrada.")
    else:
        resumo = oc.value_counts().reset_index(name="Ocorrências")
        R.tabela(resumo, "Inconsistências e alertas registrados no processamento", [3, 5, 3, 3])

    # --- Concordância -------------------------------------------------------------------------
    R.titulo("Análise de concordância", 2)
    R.par(
        f"Para programas com dois ou mais respondentes calcula-se a concordância absoluta "
        f"(percentual de metas com a mesma resposta) entre cada par. Se todos os pares atingem "
        f"{par.get('corte_concordancia', 0.8):.0%}, vale a resposta do gestor efetivo; caso "
        "contrário, o programa é reaberto para resposta conjunta, salvo exceção justificada. "
        "Os coeficientes kappa de Cohen (simples e ponderado) e o AC1 de Gwet são informativos; "
        "a interpretação usual do kappa segue Landis e Koch:"
    )
    R.tabela(
        pd.DataFrame(LANDIS_KOCH, columns=["Kappa", "Grau de concordância"]),
        "Classificação do kappa (Landis e Koch)",
        [4, 5],
    )
    pares = list(s.scalars(select(Concordancia).where(Concordancia.processamento_id == proc.id)))
    if pares:
        R.tabela(
            pd.DataFrame(
                [
                    {
                        "Programa": c.programa_codigo,
                        "Concordância": f"{c.concordancia:.1%}",
                        "Kappa": "" if c.kappa_cohen is None else f"{c.kappa_cohen:.2f}",
                        "Kappa ponderado": ""
                        if c.kappa_ponderado is None
                        else f"{c.kappa_ponderado:.2f}",
                        "AC1": "" if c.gwet_ac1 is None else f"{c.gwet_ac1:.2f}",
                        "Decisão": DECISAO.get(pp[c.programa_codigo].decisao, "")
                        if c.programa_codigo in pp
                        else "",
                    }
                    for c in pares
                ]
            ),
            "Concordância entre pares de respondentes",
            [2.5, 2.2, 1.6, 2.2, 1.5, 5],
        )
    else:
        R.par("Nenhum programa teve mais de um respondente.")

    # --- Significância ------------------------------------------------------------------------
    R.titulo("Análise de significância", 2)
    R.par(
        f"Para cada resposta aplica-se o teste qui-quadrado de independência na tabela ODS × "
        f"nível de aderência. A decisão usa o p-valor de Monte Carlo "
        f"({par.get('simulacoes_monte_carlo', 10000):,} tabelas simuladas, semente fixa), mais "
        f"adequado que o assintótico quando há muitas frequências esperadas pequenas. Ao nível de "
        f"{par.get('alfa', 0.05):.0%}, respostas não significativas são excluídas e o gestor é "
        "avisado.".replace(",", ".")
    )
    sig = {
        x.resposta_id: x
        for x in s.scalars(select(Significancia).where(Significancia.processamento_id == proc.id))
    }
    linhas = []
    for codigo, x in sorted(pp.items()):
        t = sig.get(x.resposta_id)
        linhas.append(
            {
                "Programa": codigo,
                "χ²": "" if not t or t.qui2 is None else f"{t.qui2:.1f}",
                "gl": "" if not t else t.gl,
                "p assintótico": ""
                if not t or t.p_assintotico is None
                else f"{t.p_assintotico:.4f}",
                "p Monte Carlo": ""
                if not t or t.p_monte_carlo is None
                else f"{t.p_monte_carlo:.4f}",
                "Situação": SITUACAO.get(x.situacao, x.situacao),
            }
        )
    if linhas:
        R.tabela(
            pd.DataFrame(linhas), "Teste de significância por programa", [2.5, 1.5, 1, 2.3, 2.3, 5]
        )

    # --- Resultado inicial --------------------------------------------------------------------
    R.titulo("Resultado da concordância e da significância", 2)
    resumo = pd.DataFrame(
        [
            {
                "Unidade": (
                    programas[c].unidade.sigla if c in programas and programas[c].unidade else ""
                ),
                "Programa/Ação": f"{c} – {programas[c].nome if c in programas else ''}",
                "Orçamento": moeda(float(programas[c].orcamento_oficial))
                if c in programas and programas[c].orcamento_oficial
                else "",
                "Gestor": gestor.get(c, ""),
                "Situação": SITUACAO.get(x.situacao, x.situacao),
            }
            for c, x in sorted(pp.items())
        ]
    )
    if not resumo.empty:
        R.tabela(resumo, "Resultado das análises iniciais", [2, 6.5, 2.5, 3, 3])

    # --- ANACOR e clusterização por unidade ---------------------------------------------------
    R.quebra()
    R.titulo("Análise de correspondência e clusterização")
    R.par(
        "Para cada programa incluído, a tabela ODS × nível de aderência ("
        + ("proporções por ODS" if par.get("anacor_proporcoes", True) else "contagens")
        + f") é submetida à análise de correspondência simples. Os ODS são agrupados pelo método "
        f"de Ward sobre as {par.get('anacor_dimensoes', 2)} primeiras dimensões, com consolidação "
        f"k-means (como o HCPC do FactoMineR), escolhendo-se k entre {par.get('k_min', 3)} e "
        f"{par.get('k_max', 5)} pelo critério '{par.get('criterio_k', 'silhueta')}'. "
        "Cada categoria pertence ao grupo de centróide mais próximo; "
        "cada ODS recebe a categoria do seu grupo "
        '(desempate pela maior frequência). "Não se Aplica" é publicado como "Não aderente".'
    )
    por_unidade: dict[str, list[str]] = {}
    for codigo in sorted(set(rot["codigo"])):
        p = programas.get(codigo)
        chave = p.unidade.sigla if p and p.unidade else "Sem unidade"
        por_unidade.setdefault(chave, []).append(codigo)
    for sigla, codigos in sorted(por_unidade.items()):
        R.titulo(f"Programas da {sigla}", 2)
        R.tabela(
            pd.DataFrame(
                [
                    {
                        "Programa/Ação": f"{c} – {programas[c].nome if c in programas else ''}",
                        "Orçamento": moeda(float(programas[c].orcamento_oficial))
                        if c in programas and programas[c].orcamento_oficial
                        else "",
                        "Gestor": gestor.get(c, ""),
                        "k": pp[c].k if c in pp and pp[c].k else "—",
                    }
                    for c in codigos
                ]
            ),
            f"Programas analisados — {sigla}",
            [8, 3, 3.5, 1.5],
        )
        for c in codigos:
            R.titulo(f"Programa/Ação {c}", 3)
            art = artes.get(c, {})
            R.figura(
                mapa_perceptual(art, f"Mapa perceptual — {c}"), f"Mapa perceptual do programa {c}"
            )
            R.figura(dendrograma(art, f"Dendrograma — {c}"), f"Dendrograma do programa {c}", 14)
            g = rot[rot["codigo"] == c].sort_values("ods")
            R.tabela(
                pd.DataFrame(
                    {
                        "Objetivo": [f"Objetivo {o}" for o in g["ods"]],
                        "Aderência": g["rotulo"].tolist(),
                        "Revisado": ["sim" if v else "" for v in g["revisado"]],
                    }
                ),
                f"Resultado do programa {c}",
                [4, 4, 2],
                cores_rotulo=True,
            )

    # --- Agregação ----------------------------------------------------------------------------
    niveis = tabela_niveis(s, proc)
    R.quebra()
    R.titulo("Agregação por nível da estrutura")
    if niveis.empty:
        R.par("A agregação não foi calculada neste processamento.")
    else:
        R.par(
            "Para cada unidade, a tabela de contingência é a contagem dos rótulos dos filhos "
            "(programas e subunidades) por ODS, submetida ao mesmo procedimento de análise de "
            "correspondência e clusterização. Um nível com um único filho herda os rótulos dele."
        )
        ordem = list(
            dict.fromkeys(["Organização", *sorted(set(niveis["nivel"]) - {"Organização"})])
        )
        for tipo in ordem:
            parte = niveis[niveis["nivel"] == tipo]
            quadro = parte.pivot(index="ods", columns="sigla", values="rotulo")
            for ini in range(0, quadro.shape[1], 5):  # até 5 unidades por tabela (como no modelo)
                bloco = quadro.iloc[:, ini : ini + 5]
                df = bloco.reset_index().rename(columns={"ods": "Objetivo"})
                df["Objetivo"] = [f"Objetivo {o}" for o in df["Objetivo"]]
                R.tabela(
                    df,
                    f"Quadro geral de aderência — {tipo}"
                    + (f" ({ini // 5 + 1})" if quadro.shape[1] > 5 else ""),
                    larguras=[3.2] + [2.6] * bloco.shape[1],
                    cores_rotulo=True,
                    fonte=8,
                )

    # --- Orçamento ----------------------------------------------------------------------------
    orc = orcamento_por_rotulo(s, proc)
    if not orc.empty and orc["orcamento"].sum():
        R.titulo("Visão ponderada por orçamento")
        R.par(
            "Participação do orçamento oficial dos programas incluídos em cada nível de "
            "aderência, por ODS (o orçamento de um programa conta em todos os ODS)."
        )
        largo = orc.pivot(index="ods", columns="rotulo", values="participacao").fillna(0)
        largo = largo.reindex(
            columns=[c for c in ["Alta", "Média", "Baixa", "Não aderente"] if c in largo.columns]
        )
        df = (largo * 100).round(1).astype(str).add("%").reset_index()
        df["ods"] = [f"Objetivo {o}" for o in df["ods"]]
        R.tabela(df.rename(columns={"ods": "Objetivo"}), "Participação do orçamento por aderência")

    # --- Revisões -----------------------------------------------------------------------------
    rev_p = list(
        s.scalars(
            select(ResultadoPrograma).where(
                ResultadoPrograma.processamento_id == proc.id,
                ResultadoPrograma.rotulo_final.is_not(None),
            )
        )
    )
    rev_u = list(
        s.scalars(
            select(ResultadoUnidade).where(
                ResultadoUnidade.processamento_id == proc.id,
                ResultadoUnidade.rotulo_final.is_not(None),
            )
        )
    )
    R.titulo("Revisões do administrador")
    if not rev_p and not rev_u:
        R.par("Nenhum rótulo automático foi alterado.")
    else:
        R.tabela(
            pd.DataFrame(
                [
                    {
                        "Nível": f"Programa {r.programa_codigo}",
                        "ODS": r.ods,
                        "Automático": r.rotulo_auto,
                        "Final": r.rotulo_final,
                        "Justificativa": r.justificativa,
                    }
                    for r in rev_p
                ]
                + [
                    {
                        "Nível": unidades[r.unidade_id].sigla if r.unidade_id else "Organização",
                        "ODS": r.ods,
                        "Automático": r.rotulo_auto,
                        "Final": r.rotulo_final,
                        "Justificativa": r.justificativa,
                    }
                    for r in rev_u
                ]
            ),
            "Rótulos revisados (§6.7)",
            [3.5, 1.2, 2.3, 2.3, 7],
        )

    # --- Anexo --------------------------------------------------------------------------------
    R.titulo("Anexo — parâmetros e versões")
    R.tabela(
        pd.DataFrame(
            [
                {"Item": k, "Valor": str(v)}
                for k, v in {
                    "Processamento": proc.id,
                    "Executado em": f"{proc.executado_em:%d/%m/%Y %H:%M}",
                    "Versão do aplicativo": proc.versao_app,
                    "Base ODS Brasil": f"{ref.fonte} ({ref.data_extracao:%d/%m/%Y})"
                    if ref
                    else "—",
                    "Situação": "publicado" if publicado else "preliminar",
                    "Gestores anonimizados": "sim" if anonimizar else "não",
                    **par,
                }.items()
            ]
        ),
        "Parâmetros metodológicos do processamento",
        [6, 10],
    )

    _inserir_sumario(doc, pos_sumario, R.titulos)
    _rodape(doc, f"{org.nome} · Aderência aos ODS · ciclo {ciclo.ano}")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _inserir_sumario(doc, posicao: int, titulos: list[tuple[int, str]]) -> None:
    """Sumário com os títulos de nível 1 e 2 (inserido depois da capa)."""
    ancora = doc.paragraphs[posicao]
    cab = ancora.insert_paragraph_before("Sumário")
    cab.style = doc.styles["Heading 1"]
    for nivel, texto in titulos:
        if nivel > 2:
            continue
        p = ancora.insert_paragraph_before(("    " if nivel == 2 else "") + texto)
        p.paragraph_format.space_after = Pt(2)
        if nivel == 1:
            p.runs[0].bold = True


def _rodape(doc, texto: str) -> None:
    for sec in doc.sections:
        p = sec.footer.paragraphs[0]
        p.text = texto
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in p.runs:
            r.font.size = Pt(8)
            r.font.color.rgb = RGBColor(0x80, 0x80, 0x80)


# --- PDF ---------------------------------------------------------------------------------------


def libreoffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def docx_para_pdf(docx: bytes) -> bytes:
    """Converte com o LibreOffice (sem internet). Erro claro se ele não estiver instalado."""
    exe = libreoffice()
    if exe is None:
        raise RuntimeError("LibreOffice não instalado: o PDF é gerado na versão Docker do app.")
    with tempfile.TemporaryDirectory() as tmp:
        entrada = Path(tmp) / "relatorio.docx"
        entrada.write_bytes(docx)
        # Executável localizado por shutil.which; argumentos fixos, sem shell.
        subprocess.run(  # nosec B603
            [exe, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(entrada)],
            check=True,
            capture_output=True,
            timeout=300,
            env={"HOME": tmp, "PATH": "/usr/bin:/bin:/usr/local/bin"},
        )
        return (Path(tmp) / "relatorio.pdf").read_bytes()
