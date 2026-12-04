"""Leitura do export histórico do formulário Cognito (ciclos 2023–2024, §6.2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ods_core.metas import codigo_meta_da_coluna, ordenar_metas


class ErroFormato(ValueError):
    """O arquivo não segue o formato esperado."""


@dataclass
class Coleta:
    """Respostas de um ciclo, ainda sem limpeza.

    ``respostas``: uma linha por envio (índice ``resposta_id``), com
    ``programa_bruto``, ``programa_codigo``, ``programa_nome``, ``area``,
    ``gestor``, ``orcamento`` e ``enviado_em``.

    ``itens``: uma linha por envio e uma coluna por meta (código, ex. ``"8.10"``),
    com o texto da resposta como veio do formulário.
    """

    respostas: pd.DataFrame
    itens: pd.DataFrame

    @property
    def metas(self) -> list[str]:
        return list(self.itens.columns)


_CAMPOS = {
    "area": "ÁreaGestora",
    "programa_bruto": "ProgramaAção",
    "orcamento": "OrçamentoExecutadoUSD",
    "gestor": "Gestor",
    "enviado_em": "Entry_DateSubmitted",
}


def separar_programa(texto: object) -> tuple[str | None, str]:
    """``"000012345 : Nome"`` → ``("000012345", "Nome")``; sem código → ``(None, texto)``."""
    t = " ".join(str(texto).split()) if texto is not None else ""
    if ":" in t:
        codigo, nome = t.split(":", 1)
        return codigo.strip() or None, nome.strip()
    m = re.match(r"^(\d+)\s*[-–]\s*(.+)$", t)
    if m:
        return m.group(1), m.group(2).strip()
    return None, t


def converter_orcamento(valor: object) -> float:
    """Converte o orçamento informado em número (aceita ``1234.5`` e ``1.234,50``)."""
    if valor is None:
        return np.nan
    if isinstance(valor, int | float):
        return float(valor)
    s = str(valor).strip().replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return np.nan


def ler_export_cognito(caminho: str | Path, ano: int | None = None) -> Coleta:
    """Lê o export do Cognito (uma aba, uma linha por envio).

    ``ano``: quando o formulário tem a coluna ``AnoDeExecução`` (vários ciclos no
    mesmo arquivo), mantém só as respostas daquele ano.
    """
    bruto = pd.read_excel(caminho, dtype=object)
    if ano is not None:
        if "AnoDeExecução" not in bruto.columns:
            raise ErroFormato("o arquivo não tem a coluna AnoDeExecução para filtrar por ano")
        bruto = bruto[pd.to_numeric(bruto["AnoDeExecução"], errors="coerce") == ano]
    colunas = [str(c) for c in bruto.columns]

    col_id = next((c for c in colunas if c.endswith("_Id")), None)
    faltando = [nome for nome in _CAMPOS.values() if nome not in colunas]
    if col_id is None:
        faltando.insert(0, "<formulário>_Id")
    if faltando:
        raise ErroFormato(f"colunas ausentes: {', '.join(faltando)}")

    mapa_metas: dict[str, str] = {}
    for c in colunas:
        codigo = codigo_meta_da_coluna(c)
        if codigo is None:
            continue
        if codigo in mapa_metas.values():
            raise ErroFormato(f"meta {codigo} aparece em mais de uma coluna")
        mapa_metas[c] = codigo
    if not mapa_metas:
        raise ErroFormato("nenhuma coluna de meta encontrada")

    ids = bruto[col_id].map(lambda v: str(int(v)) if isinstance(v, float) else str(v))
    if ids.duplicated().any():
        raise ErroFormato("identificadores de resposta repetidos")

    respostas = pd.DataFrame(
        {campo: bruto[nome].to_numpy() for campo, nome in _CAMPOS.items()}, index=ids
    )
    respostas.index.name = "resposta_id"
    separados = respostas["programa_bruto"].map(separar_programa)
    respostas.insert(1, "programa_codigo", separados.map(lambda x: x[0]))
    respostas.insert(2, "programa_nome", separados.map(lambda x: x[1]))
    respostas["orcamento"] = respostas["orcamento"].map(converter_orcamento).astype(float)
    respostas["enviado_em"] = pd.to_datetime(respostas["enviado_em"])

    itens = bruto[list(mapa_metas)].rename(columns=mapa_metas)
    itens.index = ids
    itens.index.name = "resposta_id"
    itens = itens[ordenar_metas(itens.columns)].astype(object)
    return Coleta(respostas=respostas, itens=itens)
