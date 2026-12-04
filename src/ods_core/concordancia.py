"""Concordância entre respondentes de um mesmo programa (§6.4).

Decisão: concordância absoluta (% de metas com a mesma resposta), por par.
Todos os pares ≥ corte → vale a resposta do gestor efetivo. Qualquer par abaixo
→ pendência de reenvio (resposta conjunta), salvo exceção justificada pelo
administrador. Kappas e Gwet AC1 são apenas informativos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
import pandas as pd

from ods_core.cadastro import Cadastro
from ods_core.constantes import CATEGORIAS, ESCORE_ORDINAL, chave_texto
from ods_core.limpeza import ResultadoLimpeza
from ods_core.ocorrencias import Ocorrencia
from ods_core.parametros import Parametros

ETAPA = "concordancia"

UNICO = "unico"
GESTOR_EFETIVO = "gestor_efetivo"
EXCECAO = "excecao"
PENDENCIA_REENVIO = "pendencia_reenvio"
PENDENCIA_GESTOR_EFETIVO = "pendencia_gestor_efetivo"

# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------


def concordancia_absoluta(a, b) -> float:
    """Proporção de itens com a mesma resposta."""
    a, b = np.asarray(a, dtype=object), np.asarray(b, dtype=object)
    return float(np.mean(a == b))


def _indices(valores, categorias) -> np.ndarray:
    pos = {c: i for i, c in enumerate(categorias)}
    return np.array([pos[v] for v in valores])


def kappa_cohen(a, b, categorias=CATEGORIAS, pesos: np.ndarray | None = None) -> float:
    """Kappa de Cohen (``pesos`` = matriz de concordância parcial; identidade = não ponderado)."""
    q = len(categorias)
    ia, ib = _indices(a, categorias), _indices(b, categorias)
    conj = np.zeros((q, q))
    np.add.at(conj, (ia, ib), 1)
    conj /= conj.sum()
    w = np.eye(q) if pesos is None else pesos
    po = float((w * conj).sum())
    pe = float((w * np.outer(conj.sum(axis=1), conj.sum(axis=0))).sum())
    return np.nan if np.isclose(pe, 1.0) else (po - pe) / (1 - pe)


def kappa_ponderado(a, b, categorias=CATEGORIAS) -> float:
    """Kappa de Cohen com pesos lineares sobre o escore ordinal (Alta=3 … NA=0)."""
    escores = np.array([ESCORE_ORDINAL[c] for c in categorias], dtype=float)
    amplitude = escores.max() - escores.min()
    pesos = 1 - np.abs(escores[:, None] - escores[None, :]) / amplitude
    return kappa_cohen(a, b, categorias, pesos)


def contagens_por_item(matriz, categorias=CATEGORIAS) -> np.ndarray:
    """``matriz`` (avaliadores × itens) → contagens (itens × categorias)."""
    m = np.asarray(matriz, dtype=object)
    return np.stack([(m == c).sum(axis=0) for c in categorias], axis=1)


def kappa_fleiss(contagens) -> float:
    """Kappa de Fleiss; ``contagens`` = itens × categorias, mesmo nº de avaliadores por item."""
    n = np.asarray(contagens, dtype=float)
    r = n.sum(axis=1)[0]
    p_j = n.sum(axis=0) / n.sum()
    p_i = ((n**2).sum(axis=1) - r) / (r * (r - 1))
    po, pe = p_i.mean(), float((p_j**2).sum())
    return np.nan if np.isclose(pe, 1.0) else float((po - pe) / (1 - pe))


def gwet_ac1(contagens) -> float:
    """AC1 de Gwet (vários avaliadores, todos avaliam todos os itens)."""
    n = np.asarray(contagens, dtype=float)
    q = n.shape[1]
    r = n.sum(axis=1)[0]
    pi = n.sum(axis=0) / n.sum()
    pa = float((((n**2).sum(axis=1) - r) / (r * (r - 1))).mean())
    pe = float((pi * (1 - pi)).sum() / (q - 1))
    return np.nan if np.isclose(pe, 1.0) else (pa - pe) / (1 - pe)


# ---------------------------------------------------------------------------
# Decisão por programa
# ---------------------------------------------------------------------------


@dataclass
class ResultadoConcordancia:
    """``pares``: uma linha por par de respondentes.
    ``programas``: uma linha por programa, com a ``decisao`` e a ``resposta_escolhida``."""

    pares: pd.DataFrame
    programas: pd.DataFrame
    ocorrencias: list[Ocorrencia] = field(default_factory=list)


def avaliar_concordancia(
    limpeza: ResultadoLimpeza,
    cadastro: Cadastro | None = None,
    parametros: Parametros | None = None,
    excecoes: dict[str, str] | None = None,
) -> ResultadoConcordancia:
    """Avalia os programas a partir das respostas válidas da limpeza.

    ``excecoes``: código do programa → justificativa (obrigatória) do administrador
    para seguir sem reenvio mesmo com concordância baixa.
    """
    cadastro = cadastro or Cadastro()
    parametros = parametros or Parametros()
    excecoes = excecoes or {}
    for codigo, justificativa in excecoes.items():
        if not str(justificativa or "").strip():
            raise ValueError(f"exceção sem justificativa para o programa {codigo}")

    validas = limpeza.respostas.loc[limpeza.ids_validos]
    log: list[Ocorrencia] = []
    linhas_pares, linhas_prog = [], []

    for codigo, grupo in validas.groupby("codigo", sort=True):
        ids = list(grupo.index)
        itens = limpeza.itens.loc[ids]
        linha = {
            "codigo": codigo,
            "n_respondentes": len(ids),
            "respostas": ids,
            "menor_concordancia": np.nan,
            "kappa_fleiss": np.nan,
            "gwet_ac1": np.nan,
            "decisao": UNICO,
            "resposta_escolhida": ids[0] if len(ids) == 1 else None,
            "justificativa": None,
        }
        if len(ids) == 1:
            linhas_prog.append(linha)
            continue

        for ra, rb in combinations(ids, 2):
            a, b = itens.loc[ra].to_numpy(), itens.loc[rb].to_numpy()
            linhas_pares.append(
                {
                    "codigo": codigo,
                    "resposta_a": ra,
                    "resposta_b": rb,
                    "gestor_a": grupo.at[ra, "gestor_padrao"],
                    "gestor_b": grupo.at[rb, "gestor_padrao"],
                    "concordancia": concordancia_absoluta(a, b),
                    "kappa_cohen": kappa_cohen(a, b),
                    "kappa_ponderado": kappa_ponderado(a, b),
                    "gwet_ac1": gwet_ac1(contagens_por_item([a, b])),
                }
            )
        pares_prog = [p for p in linhas_pares if p["codigo"] == codigo]
        menor = min(p["concordancia"] for p in pares_prog)
        contagens = contagens_por_item(itens.to_numpy())
        linha["menor_concordancia"] = menor
        linha["kappa_fleiss"] = kappa_fleiss(contagens) if len(ids) >= 3 else np.nan
        linha["gwet_ac1"] = gwet_ac1(contagens)

        def registrar(regra: str, tipo: str, detalhe: str, _c=codigo) -> None:
            log.append(Ocorrencia(ETAPA, regra, tipo, detalhe, None, _c))

        abaixo = menor < parametros.corte_concordancia - 1e-9  # tolerância de arredondamento
        if abaixo and codigo not in excecoes:
            linha["decisao"] = PENDENCIA_REENVIO
            registrar(
                "concordancia_baixa",
                "pendencia",
                f"concordância mínima entre pares {menor:.1%} < {parametros.corte_concordancia:.0%}"
                ": reabrir para resposta conjunta",
            )
            linhas_prog.append(linha)
            continue
        if abaixo:
            linha["justificativa"] = excecoes[codigo]
            registrar(
                "excecao",
                "informacao",
                f"concordância {menor:.1%} abaixo do corte; exceção do administrador: "
                f"{excecoes[codigo]}",
            )

        efetivo = cadastro.gestor_efetivo.get(codigo)
        chave = chave_texto(efetivo) if efetivo else None
        escolhidas = [rid for rid in ids if grupo.at[rid, "gestor_chave"] == chave]
        if not escolhidas:
            linha["decisao"] = PENDENCIA_GESTOR_EFETIVO
            motivo = (
                "gestor efetivo não cadastrado"
                if not efetivo
                else "gestor efetivo cadastrado não está entre os respondentes"
            )
            registrar("gestor_efetivo", "pendencia", motivo)
        else:
            linha["decisao"] = EXCECAO if abaixo else GESTOR_EFETIVO
            linha["resposta_escolhida"] = escolhidas[-1]
        linhas_prog.append(linha)

    pares = pd.DataFrame(
        linhas_pares,
        columns=[
            "codigo", "resposta_a", "resposta_b", "gestor_a", "gestor_b",
            "concordancia", "kappa_cohen", "kappa_ponderado", "gwet_ac1",
        ],
    )  # fmt: skip
    programas = pd.DataFrame(linhas_prog).set_index("codigo") if linhas_prog else pd.DataFrame()
    return ResultadoConcordancia(pares=pares, programas=programas, ocorrencias=log)
