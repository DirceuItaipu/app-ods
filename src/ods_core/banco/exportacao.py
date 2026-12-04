"""Exportações dos resultados (§6.9): Excel, CSV e formato compatível com o Power BI atual.

O formato Power BI reproduz as colunas das tabelas ``ods programas`` / ``ods areas`` /
``ods diretorias`` usadas em 2023–2024: ``Area;Programa;Orçamento;Gestor;Ano;Objetivo 1…``.
Com ``anonimizar=True`` os nomes de gestores viram "Gestor 1", "Gestor 2"… (LGPD).
"""

from __future__ import annotations

import io
import zipfile

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.agregacao import orcamento_por_rotulo, rotulos_dos_programas, tabela_niveis
from ods_core.banco.modelos import Ciclo, Processamento, Programa, ProgramaProcessado, Unidade


def _gestores_anonimos(nomes: list[str]) -> dict[str, str]:
    unicos = sorted({n for n in nomes if n})
    return {n: f"Gestor {i}" for i, n in enumerate(unicos, start=1)}


def tabelas_de_resultado(s: Session, proc: Processamento, anonimizar: bool = False) -> dict:
    """Todas as tabelas exportáveis de um processamento (DataFrames)."""
    ciclo = s.get(Ciclo, proc.ciclo_id)
    programas = {
        p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
    }
    gestores = [p.gestor_efetivo.nome for p in programas.values() if p.gestor_efetivo]
    apelido = _gestores_anonimos(gestores) if anonimizar else {}

    def gestor(p: Programa | None) -> str:
        nome = p.gestor_efetivo.nome if p and p.gestor_efetivo else ""
        return apelido.get(nome, nome) if anonimizar else nome

    situacao = pd.DataFrame(
        [
            {
                "codigo": pp.programa_codigo,
                "programa": programas[pp.programa_codigo].nome
                if pp.programa_codigo in programas
                else "",
                "unidade": (
                    programas[pp.programa_codigo].unidade.sigla
                    if pp.programa_codigo in programas and programas[pp.programa_codigo].unidade
                    else ""
                ),
                "gestor_efetivo": gestor(programas.get(pp.programa_codigo)),
                "respondentes": pp.n_respondentes,
                "decisao_concordancia": pp.decisao,
                "p_monte_carlo": pp.p_monte_carlo,
                "situacao": pp.situacao,
                "k": pp.k,
            }
            for pp in s.scalars(
                select(ProgramaProcessado).where(ProgramaProcessado.processamento_id == proc.id)
            )
        ]
    )

    rot = rotulos_dos_programas(s, proc)
    largo = (
        rot.pivot(index="codigo", columns="ods", values="rotulo")
        if not rot.empty
        else pd.DataFrame()
    )
    niveis = tabela_niveis(s, proc)
    return {
        "situacao_programas": situacao,
        "rotulos_programas": rot,
        "rotulos_programas_largo": largo,
        "rotulos_niveis": niveis,
        "orcamento_por_rotulo": orcamento_por_rotulo(s, proc),
        "parametros": pd.DataFrame(
            [
                {"chave": k, "valor": str(v)}
                for k, v in {
                    **proc.parametros,
                    "versao_app": proc.versao_app,
                    "processamento": proc.id,
                    "ciclo": ciclo.ano,
                }.items()
            ]
        ),
    }


def excel(s: Session, proc: Processamento, anonimizar: bool = False) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as xl:
        for nome, df in tabelas_de_resultado(s, proc, anonimizar).items():
            df.to_excel(xl, sheet_name=nome[:31], index=nome == "rotulos_programas_largo")
    return buf.getvalue()


def csv_zip(s: Session, proc: Processamento, anonimizar: bool = False) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, df in tabelas_de_resultado(s, proc, anonimizar).items():
            z.writestr(
                f"{nome}.csv",
                df.to_csv(index=nome == "rotulos_programas_largo", sep=";", encoding="utf-8"),
            )
    return buf.getvalue()


def power_bi(s: Session, proc: Processamento, anonimizar: bool = False) -> bytes:
    """ZIP com ``ods_programas.csv`` e um CSV por nível da hierarquia (ex.: ``ods_area.csv``)."""
    ciclo = s.get(Ciclo, proc.ciclo_id)
    programas = {
        p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
    }
    rot = rotulos_dos_programas(s, proc)
    n_ods = int(rot["ods"].max()) if not rot.empty else 17
    objetivos = [f"Objetivo {i}" for i in range(1, n_ods + 1)]
    apelido = (
        _gestores_anonimos([p.gestor_efetivo.nome for p in programas.values() if p.gestor_efetivo])
        if anonimizar
        else {}
    )
    linhas = []
    for codigo, g in rot.groupby("codigo"):
        p = programas.get(codigo)
        nome = p.gestor_efetivo.nome if p and p.gestor_efetivo else ""
        por_ods = g.set_index("ods")["rotulo"]
        linhas.append(
            {
                "Area": p.unidade.sigla if p and p.unidade else "",
                "Programa": f"{codigo} : {p.nome}" if p else codigo,
                "Orçamento": float(p.orcamento_oficial) if p and p.orcamento_oficial else None,
                "Gestor": apelido.get(nome, nome),
                "Ano": ciclo.ano,
                **{f"Objetivo {o}": por_ods.get(o, "") for o in range(1, n_ods + 1)},
            }
        )
    arquivos = {
        "ods_programas.csv": pd.DataFrame(
            linhas, columns=["Area", "Programa", "Orçamento", "Gestor", "Ano", *objetivos]
        )
    }
    niveis = tabela_niveis(s, proc)
    if not niveis.empty:
        for nivel, g in niveis.groupby("nivel"):
            largo = g.pivot(index=["sigla", "nome"], columns="ods", values="rotulo").reset_index()
            largo.columns = ["Sigla", "Nome", *[f"Objetivo {c}" for c in largo.columns[2:]]]
            largo.insert(2, "Ano", ciclo.ano)
            arquivos[f"ods_{nivel.lower().replace(' ', '_')}.csv"] = largo
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, df in arquivos.items():
            z.writestr(nome, df.to_csv(index=False, sep=";", encoding="utf-8"))
    return buf.getvalue()


def unidades_por_nivel(s: Session, ciclo: Ciclo) -> dict[str, list[Unidade]]:
    por: dict[str, list[Unidade]] = {}
    for u in s.scalars(select(Unidade).where(Unidade.ciclo_id == ciclo.id).order_by(Unidade.sigla)):
        por.setdefault(u.nivel, []).append(u)
    return por
