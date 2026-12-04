"""Encadeia as etapas da fase 1: limpeza → concordância → significância."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ods_core import __version__
from ods_core.cadastro import Cadastro
from ods_core.concordancia import ResultadoConcordancia, avaliar_concordancia
from ods_core.leitura import Coleta
from ods_core.limpeza import ResultadoLimpeza, limpar
from ods_core.ocorrencias import para_dataframe
from ods_core.parametros import Parametros
from ods_core.significancia import testar_respostas

INCLUIDO = "incluido"
EXCLUIDO = "excluido_nao_significativo"
PENDENTE = "pendente"


@dataclass
class ResultadoFase1:
    limpeza: ResultadoLimpeza
    concordancia: ResultadoConcordancia
    #: Teste de cada resposta válida (inclusive as que não foram escolhidas).
    significancia: pd.DataFrame
    #: Uma linha por programa: decisão de concordância, resposta usada e situação final.
    programas: pd.DataFrame
    ocorrencias: pd.DataFrame
    #: Parâmetros e versão gravados junto com o resultado (§7.3).
    registro: dict


def processar(
    coleta: Coleta,
    cadastro: Cadastro | None = None,
    parametros: Parametros | None = None,
    correcoes_programa: dict[str, str] | None = None,
    excecoes: dict[str, str] | None = None,
) -> ResultadoFase1:
    parametros = parametros or Parametros()
    limpeza = limpar(coleta, cadastro, parametros, correcoes_programa)
    concordancia = avaliar_concordancia(limpeza, cadastro, parametros, excecoes)

    validas = limpeza.ids_validos
    significancia, log_sig = testar_respostas(
        limpeza.itens.loc[validas], parametros, limpeza.respostas["codigo"]
    )

    programas = concordancia.programas.copy()
    if not programas.empty:
        escolhida = programas["resposta_escolhida"].astype(object)
        tem = escolhida.notna()
        sig = [
            significancia.at[r, "significativo"] if t else None
            for r, t in zip(escolhida, tem, strict=True)
        ]
        programas["p_monte_carlo"] = [
            significancia.at[r, "p_monte_carlo"] if t else float("nan")
            for r, t in zip(escolhida, tem, strict=True)
        ]
        programas["situacao"] = [
            PENDENTE if s is None else (INCLUIDO if s else EXCLUIDO) for s in sig
        ]

    # Exclusões só contam para a resposta que representa o programa.
    escolhidas = set(programas["resposta_escolhida"].dropna()) if not programas.empty else set()
    log_sig = [o for o in log_sig if o.tipo != "exclusao" or o.resposta_id in escolhidas]

    ocorrencias = para_dataframe(limpeza.ocorrencias + concordancia.ocorrencias + log_sig)
    registro = {"versao_app": __version__, "parametros": parametros.como_dict()}
    return ResultadoFase1(limpeza, concordancia, significancia, programas, ocorrencias, registro)
