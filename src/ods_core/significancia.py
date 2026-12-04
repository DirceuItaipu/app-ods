"""Teste de significância de cada resposta (§6.5).

Qui-quadrado de independência na tabela ODS × categoria de resposta. A decisão
usa o p-valor de Monte Carlo (tabelas aleatórias com as mesmas margens, como o
``chisq.test(simulate.p.value = TRUE)`` do R); o p-valor assintótico é registrado
para comparação. Com ~80% das células com frequência esperada < 5, a
aproximação assintótica não é confiável — daí o Monte Carlo.
"""

from __future__ import annotations

import zlib

import numpy as np
import pandas as pd
from scipy import stats

from ods_core.constantes import CATEGORIAS
from ods_core.metas import ods_da_meta
from ods_core.ocorrencias import Ocorrencia
from ods_core.parametros import Parametros

ETAPA = "significancia"

# Mesma tolerância do R: STATISTIC >= almost.1 * observado
_QUASE_1 = 1 - 64 * np.finfo(float).eps


def tabela_contingencia(respostas_meta: pd.Series, categorias=CATEGORIAS) -> pd.DataFrame:
    """Uma resposta (meta → categoria) → contagens ODS × categoria (todas as categorias)."""
    ods = respostas_meta.index.map(ods_da_meta)
    tabela = pd.crosstab(ods, respostas_meta.to_numpy())
    tabela = tabela.reindex(columns=list(categorias), fill_value=0)
    tabela.index.name, tabela.columns.name = "ods", "categoria"
    return tabela


def _estatistica(observado: np.ndarray, esperado: np.ndarray) -> np.ndarray:
    return ((observado - esperado) ** 2 / esperado).sum(axis=(-2, -1))


def testar_tabela(tabela, simulacoes: int, gerador: np.random.Generator) -> dict:
    """Qui-quadrado com p-valor assintótico e de Monte Carlo.

    Colunas (categorias) sem nenhuma resposta são retiradas antes do teste.
    Com menos de duas categorias o teste não é possível (``testavel = False``).
    """
    t = np.asarray(tabela, dtype=float)
    t = t[:, t.sum(axis=0) > 0]
    t = t[t.sum(axis=1) > 0, :]
    n_cat = t.shape[1]
    if n_cat < 2 or t.shape[0] < 2:
        return {
            "n_categorias": n_cat, "testavel": False, "qui2": np.nan, "gl": 0,
            "p_assintotico": np.nan, "p_monte_carlo": np.nan,
        }  # fmt: skip

    linhas, colunas = t.sum(axis=1), t.sum(axis=0)
    esperado = np.outer(linhas, colunas) / t.sum()
    qui2 = float(_estatistica(t, esperado))
    gl = (t.shape[0] - 1) * (t.shape[1] - 1)
    p_assint = float(stats.chi2.sf(qui2, gl))

    simuladas = stats.random_table(linhas.astype(int), colunas.astype(int), seed=gerador).rvs(
        size=simulacoes
    )
    extremos = int((_estatistica(simuladas, esperado) >= _QUASE_1 * qui2).sum())
    p_mc = (1 + extremos) / (simulacoes + 1)
    return {
        "n_categorias": n_cat, "testavel": True, "qui2": qui2, "gl": gl,
        "p_assintotico": p_assint, "p_monte_carlo": p_mc,
    }  # fmt: skip


def gerador_para(chave: str, semente: int) -> np.random.Generator:
    """Gerador próprio de cada resposta: o resultado não depende da ordem nem de
    quais outras respostas estão no lote."""
    return np.random.default_rng(np.random.SeedSequence([semente, zlib.crc32(chave.encode())]))


def chave_conteudo(respostas_meta: pd.Series) -> str:
    """Chave da semente a partir do conteúdo (meta=resposta): a mesma resposta tem
    sempre o mesmo p-valor, mesmo reimportada com outro identificador."""
    return "|".join(f"{m}={v}" for m, v in respostas_meta.items())


def testar_respostas(
    itens: pd.DataFrame,
    parametros: Parametros | None = None,
    codigos: pd.Series | None = None,
) -> tuple[pd.DataFrame, list[Ocorrencia]]:
    """Testa cada linha de ``itens`` (resposta × meta).

    Devolve uma tabela por resposta (``significativo`` = p de Monte Carlo < alfa)
    e as ocorrências (não testável → alerta; não significativo → exclusão).
    """
    parametros = parametros or Parametros()
    linhas, log = [], []
    for rid, respostas_meta in itens.iterrows():
        codigo = None if codigos is None else codigos.get(rid)
        resultado = testar_tabela(
            tabela_contingencia(respostas_meta),
            parametros.simulacoes_monte_carlo,
            gerador_para(chave_conteudo(respostas_meta), parametros.semente),
        )
        resultado["significativo"] = bool(
            resultado["testavel"] and resultado["p_monte_carlo"] < parametros.alfa
        )
        if not resultado["testavel"]:
            log.append(
                Ocorrencia(
                    ETAPA, "sem_variacao", "alerta",
                    "uma só categoria de resposta: teste impossível; "
                    "tratada como não significativa",
                    str(rid), codigo,
                )
            )  # fmt: skip
        elif not resultado["significativo"]:
            log.append(
                Ocorrencia(
                    ETAPA, "nao_significativa", "exclusao",
                    f"p (Monte Carlo) = {resultado['p_monte_carlo']:.4f} ≥ {parametros.alfa}: "
                    "excluir do ciclo e avisar o gestor",
                    str(rid), codigo,
                )
            )  # fmt: skip
        linhas.append({"resposta_id": str(rid), **resultado})
    tabela = pd.DataFrame(linhas).set_index("resposta_id") if linhas else pd.DataFrame()
    return tabela, log
