"""Classificação automática da aderência de um programa a cada ODS (§6.6).

1. Tabela ODS × categoria (proporções por ODS ou contagens).
2. ANACOR com 2 dimensões.
3. Ward ponderado + consolidação k-means, k escolhido automaticamente.
4. Rótulo: cada categoria pertence ao grupo de centróide mais próximo (decisão
   de 04/12/2026). Cada ODS recebe a categoria do seu grupo:
   * 1 categoria no grupo → ela;
   * 2+ categorias → a mais frequente no programa (empate → a mais próxima do centróide);
   * nenhuma categoria → a categoria mais próxima do centróide do grupo.
5. Uma só dimensão (2 categorias respondidas): o ODS recebe a categoria do mesmo
   lado do eixo (empate em zero → a mais frequente).
6. "Não se Aplica" vira "Não aderente".
7. Validação paralela: escore ordinal por ODS (média e máximo), com alerta quando o
   rótulo fica acima do máximo respondido ou abaixo da média arredondada para baixo.
"""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ods_core.anacor import ResultadoCA, anacor, preparar_tabela, residuos_ajustados
from ods_core.clusterizacao import Arvore, escolher_k, particionar
from ods_core.constantes import CATEGORIAS, ESCORE_ORDINAL, NAO_SE_APLICA
from ods_core.metas import ods_da_meta
from ods_core.parametros import Parametros
from ods_core.significancia import tabela_contingencia

NAO_ADERENTE = "Não aderente"


def rotulo_final(categoria: str) -> str:
    return NAO_ADERENTE if categoria == NAO_SE_APLICA else categoria


@dataclass
class Classificacao:
    """Resultado e artefatos (§6.6, item 9) da classificação de um programa."""

    #: Contagens ODS × categoria (todas as categorias).
    contagens: pd.DataFrame
    residuos: pd.DataFrame
    ca: ResultadoCA
    #: Uma linha por ODS: grupo, categoria, rótulo, regra aplicada, escores e alerta.
    rotulos: pd.DataFrame
    k: int | None = None
    escolha_k: dict = field(default_factory=dict)
    #: Centros dos grupos (grupo 1…k × dimensões).
    centros: pd.DataFrame | None = None
    #: Grupo de cada categoria (centróide mais próximo).
    grupo_das_categorias: pd.Series | None = None
    arvore: Arvore | None = None
    pesos: np.ndarray | None = None
    #: Dimensões usadas na clusterização (> 2 só com autovalores empatados — decisão M11).
    dimensoes_clusterizacao: int = 2

    @property
    def alertas(self) -> list[str]:
        return [a for a in self.rotulos["alerta"] if a]


def escore_ordinal(respostas_meta: pd.Series) -> pd.DataFrame:
    """Escore por ODS: Alta=3, Média=2, Baixa=1, Não se Aplica=0 (média e máximo)."""
    escores = respostas_meta.map(ESCORE_ORDINAL).astype(float)
    ods = respostas_meta.index.map(ods_da_meta)
    agrupado = escores.groupby(ods)
    return pd.DataFrame({"escore_medio": agrupado.mean(), "escore_maximo": agrupado.max()})


def _alerta_escore(categoria: str, medio: float, maximo: float) -> str | None:
    e = ESCORE_ORDINAL[categoria]
    if e > maximo:
        return f"rótulo acima da maior resposta dada ao ODS (máx. {maximo:.0f})"
    if e < math.floor(medio):
        return f"rótulo abaixo do escore médio do ODS ({medio:.2f})"
    return None


def dimensoes_para_clusterizar(autovalores: np.ndarray, desejadas: int, tol: float = 1e-8) -> int:
    """Nº de dimensões para a clusterização (decisão M11).

    Se o último autovalor retido empata com o seguinte, o plano das ``desejadas``
    dimensões não é único (qualquer rotação dentro do autoespaço é válida) e o
    resultado dependeria da biblioteca numérica. Nesse caso incluem-se as
    dimensões empatadas — as distâncias passam a não depender da rotação.
    """
    d = min(desejadas, len(autovalores))
    while d < len(autovalores) and abs(autovalores[d - 1] - autovalores[d]) <= tol * autovalores[0]:
        d += 1
    return max(d, 1)


def classificar(respostas_meta: pd.Series, parametros: Parametros | None = None) -> Classificacao:
    """Classifica uma resposta (meta → categoria) já validada e significativa."""
    return classificar_tabela(
        tabela_contingencia(respostas_meta),
        escore_ordinal(respostas_meta),
        respostas_meta.to_json(),
        parametros,
    )


def classificar_tabela(
    contagens: pd.DataFrame,
    escores: pd.DataFrame,
    chave_semente: str,
    parametros: Parametros | None = None,
) -> Classificacao:
    """Classifica uma tabela ODS × categoria (resposta de um programa ou agregação).

    ``escores``: escore ordinal por ODS (colunas ``escore_medio`` e ``escore_maximo``).
    ``chave_semente``: texto estável que identifica a tabela (reprodutibilidade).
    """
    p = parametros or Parametros()
    contagens = contagens.reindex(columns=list(CATEGORIAS), fill_value=0)
    presentes = [c for c in CATEGORIAS if contagens[c].sum() > 0]
    if len(presentes) == 1:
        # Uma só categoria em toda a tabela: não há ANACOR possível nem necessária.
        rotulos = pd.DataFrame(
            {"grupo": None, "categoria": presentes[0], "regra": "categoria_unica"},
            index=contagens.index,
        )
        rotulos.index.name = "ods"
        rotulos["rotulo"] = rotulos["categoria"].map(rotulo_final)
        rotulos = rotulos.join(escores)
        rotulos["alerta"] = None
        vazio = pd.DataFrame(index=contagens.index)
        ca_vazio = ResultadoCA(
            contagens,
            np.array([]),
            vazio,
            pd.DataFrame(index=presentes),
            pd.Series(dtype=float),
            pd.Series(dtype=float),
        )
        return Classificacao(contagens, vazio, ca_vazio, rotulos, dimensoes_clusterizacao=0)
    tabela = preparar_tabela(contagens, p.anacor_proporcoes)
    ca_mapa = anacor(tabela, p.anacor_dimensoes)  # mapa perceptual (2D)
    dimensoes = dimensoes_para_clusterizar(ca_mapa.autovalores, p.anacor_dimensoes)
    ca = ca_mapa if dimensoes == ca_mapa.n_dimensoes else anacor(tabela, dimensoes)
    frequencia = contagens.sum(axis=0)
    # Arredondamento: pontos idênticos ficam idênticos em qualquer plataforma.
    coord_l = np.round(ca.linhas.to_numpy(), 10)
    coord_c = np.round(ca.colunas.to_numpy(), 10)
    categorias = list(ca.colunas.index)

    def mais_frequente(opcoes: list[str], centro: np.ndarray | None = None) -> str:
        """Maior frequência no programa; empate → mais próxima do centro (ou ordem padrão)."""

        def chave(cat: str):
            distancia = 0.0
            if centro is not None:
                distancia = float(((coord_c[categorias.index(cat)] - centro) ** 2).sum())
            return (-frequencia[cat], distancia, CATEGORIAS.index(cat))

        return min(opcoes, key=chave)

    linhas = []
    resultado = Classificacao(contagens, residuos_ajustados(tabela), ca_mapa, pd.DataFrame())
    resultado.dimensoes_clusterizacao = dimensoes

    if ca.n_dimensoes == 1:
        # Uma só dimensão: categoria do mesmo lado do eixo.
        for ods, x in zip(ca.linhas.index, coord_l[:, 0], strict=True):
            mesmo_lado = [c for c, y in zip(categorias, coord_c[:, 0], strict=True) if x * y > 0]
            cat = mais_frequente(mesmo_lado or categorias)
            linhas.append({"ods": ods, "grupo": None, "categoria": cat, "regra": "uma_dimensao"})
    else:
        pesos = tabela.sum(axis=1).to_numpy()
        gerador = np.random.default_rng(
            np.random.SeedSequence([p.semente, zlib.crc32(chave_semente.encode())])
        )
        k, escolha = escolher_k(
            coord_l,
            pesos,
            p.k_min,
            p.k_max,
            p.criterio_k,
            p.kmeans_iter_max,
            p.gap_referencias,
            gerador,
        )
        grupos, centros, arvore = particionar(coord_l, pesos, k, p.kmeans_iter_max)
        # Categoria → grupo de centróide mais próximo
        d = ((coord_c[:, None, :] - centros[None, :, :]) ** 2).sum(axis=2)
        grupo_cat = pd.Series(d.argmin(axis=1) + 1, index=categorias, name="grupo")
        rotulo_grupo: dict[int, tuple[str, str]] = {}
        for g in range(1, len(centros) + 1):
            centro = centros[g - 1]
            presentes = list(grupo_cat.index[grupo_cat == g])
            if len(presentes) == 1:
                rotulo_grupo[g] = (presentes[0], "categoria_do_grupo")
            elif presentes:
                rotulo_grupo[g] = (mais_frequente(presentes, centro), "desempate_frequencia")
            else:
                mais_proxima = categorias[int(d[:, g - 1].argmin())]
                rotulo_grupo[g] = (mais_proxima, "centroide_mais_proximo")
        for ods, g in zip(ca.linhas.index, grupos, strict=True):
            cat, regra = rotulo_grupo[int(g)]
            linhas.append({"ods": ods, "grupo": int(g), "categoria": cat, "regra": regra})
        dims = list(ca.linhas.columns)  # dimensões usadas na clusterização
        resultado.k, resultado.escolha_k = k, escolha
        resultado.centros = pd.DataFrame(centros, index=range(1, len(centros) + 1), columns=dims)
        resultado.grupo_das_categorias = grupo_cat
        resultado.arvore, resultado.pesos = arvore, pesos

    rotulos = pd.DataFrame(linhas).set_index("ods")
    rotulos["rotulo"] = rotulos["categoria"].map(rotulo_final)
    rotulos = rotulos.join(escores)
    rotulos["alerta"] = [
        _alerta_escore(c, m, x)
        for c, m, x in zip(
            rotulos["categoria"], rotulos["escore_medio"], rotulos["escore_maximo"], strict=True
        )
    ]
    resultado.rotulos = rotulos
    return resultado
