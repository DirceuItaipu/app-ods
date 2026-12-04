"""Análise de correspondência simples (ANACOR) — §6.6, itens 1, 2 e 9.

Reproduz o ``CA`` do FactoMineR: decomposição em valores singulares da matriz
de resíduos padronizados, coordenadas principais de linhas e colunas e a mesma
convenção de sinal dos eixos (soma das coordenadas-coluna positiva).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class ResultadoCA:
    #: Tabela efetivamente analisada (contagens ou proporções por linha).
    tabela: pd.DataFrame
    #: Autovalores (inércia de cada dimensão) — todas as dimensões.
    autovalores: np.ndarray
    #: Coordenadas principais das linhas (ODS) nas ``n_dimensoes`` primeiras dimensões.
    linhas: pd.DataFrame
    #: Coordenadas principais das colunas (categorias).
    colunas: pd.DataFrame
    massas_linha: pd.Series
    massas_coluna: pd.Series

    @property
    def inercia_total(self) -> float:
        return float(self.autovalores.sum())

    @property
    def percentual_inercia(self) -> np.ndarray:
        return self.autovalores / self.autovalores.sum() * 100

    @property
    def n_dimensoes(self) -> int:
        return self.linhas.shape[1]


def residuos_ajustados(tabela: pd.DataFrame) -> pd.DataFrame:
    """Resíduos padronizados ajustados (como ``descr::CrossTable(asresid = TRUE)``)."""
    n = tabela.to_numpy(dtype=float)
    total = n.sum()
    r, c = n.sum(axis=1) / total, n.sum(axis=0) / total
    esperado = np.outer(r, c) * total
    with np.errstate(divide="ignore", invalid="ignore"):
        res = (n - esperado) / np.sqrt(esperado * np.outer(1 - r, 1 - c))
    return pd.DataFrame(res, index=tabela.index, columns=tabela.columns)


def preparar_tabela(tabela: pd.DataFrame, proporcoes: bool) -> pd.DataFrame:
    """Retira linhas/colunas vazias e, se pedido, converte cada linha em proporções.

    Com proporções, cada ODS pesa o mesmo, independentemente do número de metas.
    """
    t = tabela.loc[tabela.sum(axis=1) > 0, tabela.sum(axis=0) > 0].astype(float)
    if proporcoes:
        t = t.div(t.sum(axis=1), axis=0)
    return t


def anacor(tabela: pd.DataFrame, n_dimensoes: int = 2) -> ResultadoCA:
    """ANACOR de uma tabela já preparada (ver ``preparar_tabela``).

    Usa ``min(n_dimensoes, linhas − 1, colunas − 1)`` dimensões.
    """
    n = tabela.to_numpy(dtype=float)
    p = n / n.sum()
    r, c = p.sum(axis=1), p.sum(axis=0)
    s = (p - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    u, sv, vt = np.linalg.svd(s, full_matrices=False)

    max_dim = min(n.shape[0] - 1, n.shape[1] - 1)
    sv = sv[:max_dim]
    autovalores = sv**2
    k = max(1, min(n_dimensoes, max_dim))
    u, v = u[:, :k], vt[:k, :].T

    # Convenção do FactoMineR (svd.triplet): só inverte o sinal com 2+ dimensões.
    if k > 1:
        sinal = np.sign(v.sum(axis=0))
        sinal[sinal == 0] = 1
        u, v = u * sinal, v * sinal

    coord_l = u / np.sqrt(r)[:, None] * sv[:k]
    coord_c = v / np.sqrt(c)[:, None] * sv[:k]
    dims = [f"Dim {i + 1}" for i in range(k)]
    return ResultadoCA(
        tabela=tabela,
        autovalores=autovalores,
        linhas=pd.DataFrame(coord_l, index=tabela.index, columns=dims),
        colunas=pd.DataFrame(coord_c, index=tabela.columns, columns=dims),
        massas_linha=pd.Series(r, index=tabela.index),
        massas_coluna=pd.Series(c, index=tabela.columns),
    )
