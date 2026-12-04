"""Agregação dos resultados pelos níveis da hierarquia (§6.8) — núcleo, sem banco.

* ``agregar_rotulos`` (método padrão, continuidade com 2023/2024): a tabela do nível
  é a contagem dos rótulos dos filhos por ODS; segue a mesma ANACOR + clusterização.
* ``agregar_respostas`` (alternativo): soma das tabelas ODS × resposta dos programas.
* ``ponderacao_orcamento``: participação do orçamento em cada rótulo, por ODS.
"""

from __future__ import annotations

import pandas as pd

from ods_core.classificacao import NAO_ADERENTE, Classificacao, classificar_tabela
from ods_core.constantes import CATEGORIAS, ESCORE_ORDINAL, NAO_SE_APLICA
from ods_core.parametros import Parametros

#: Rótulo publicado → categoria usada na tabela de contingência.
CATEGORIA_DO_ROTULO = {r: r for r in CATEGORIAS[:3]} | {NAO_ADERENTE: NAO_SE_APLICA}
ROTULOS = (*CATEGORIAS[:3], NAO_ADERENTE)


def tabela_dos_rotulos(filhos: dict[str, pd.Series]) -> pd.DataFrame:
    """Filhos (nome → rótulo por ODS) → contagens ODS × categoria."""
    df = pd.DataFrame(filhos)  # linhas = ODS, colunas = filhos
    cat = df.map(lambda r: CATEGORIA_DO_ROTULO.get(r))
    tabela = pd.DataFrame({c: (cat == c).sum(axis=1) for c in CATEGORIAS}, index=df.index)
    tabela.index.name, tabela.columns.name = "ods", "categoria"
    return tabela


def escores_dos_rotulos(filhos: dict[str, pd.Series]) -> pd.DataFrame:
    df = pd.DataFrame(filhos).map(lambda r: ESCORE_ORDINAL[CATEGORIA_DO_ROTULO[r]])
    return pd.DataFrame({"escore_medio": df.mean(axis=1), "escore_maximo": df.max(axis=1)})


def agregar_rotulos(
    filhos: dict[str, pd.Series], chave: str, parametros: Parametros | None = None
) -> Classificacao:
    """Classifica um nível a partir dos rótulos dos filhos (um rótulo por ODS cada)."""
    if not filhos:
        raise ValueError("nível sem filhos classificados")
    tabela = tabela_dos_rotulos(filhos)
    escores = escores_dos_rotulos(filhos)
    if len(filhos) == 1:
        # Um único filho: o nível herda os rótulos dele.
        unico = next(iter(filhos.values()))
        rotulos = pd.DataFrame(
            {
                "grupo": None,
                "categoria": unico.map(CATEGORIA_DO_ROTULO),
                "regra": "filho_unico",
                "rotulo": unico,
            },
            index=unico.index,
        )
        rotulos.index.name = "ods"
        rotulos = rotulos.join(escores)
        rotulos["alerta"] = None
        c = classificar_tabela(tabela, escores, chave, parametros)
        c.rotulos = rotulos
        return c
    return classificar_tabela(tabela, escores, chave, parametros)


def agregar_respostas(
    tabelas: list[pd.DataFrame],
    escores: list[pd.DataFrame],
    chave: str,
    parametros: Parametros | None = None,
) -> Classificacao:
    """Método alternativo: soma as tabelas ODS × resposta dos programas do nível."""
    if not tabelas:
        raise ValueError("nível sem programas classificados")
    soma = sum(t.reindex(columns=list(CATEGORIAS), fill_value=0) for t in tabelas)
    juntos = pd.concat(escores)
    esc = juntos.groupby(level=0).agg(
        escore_medio=("escore_medio", "mean"), escore_maximo=("escore_maximo", "max")
    )
    return classificar_tabela(soma, esc, chave, parametros)


def ponderacao_orcamento(rotulos: pd.DataFrame, orcamento: dict[str, float]) -> pd.DataFrame:
    """Participação do orçamento por ODS e rótulo.

    ``rotulos``: colunas ``codigo``, ``ods``, ``rotulo``. Programas sem orçamento valem 0.
    """
    df = rotulos.assign(orcamento=rotulos["codigo"].map(orcamento).fillna(0.0).astype(float))
    soma = df.groupby(["ods", "rotulo"], as_index=False)["orcamento"].sum()
    total = df.groupby("ods")["orcamento"].sum()
    soma["participacao"] = soma.apply(
        lambda r: r["orcamento"] / total[r["ods"]] if total[r["ods"]] else 0.0, axis=1
    )
    return soma
