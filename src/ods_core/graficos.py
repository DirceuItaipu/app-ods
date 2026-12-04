"""Gráficos estáticos (PNG) para relatórios e painel: mapa perceptual e dendrograma.

Desenhados a partir dos artefatos gravados (``artefatos_classificacao``), de modo que
um relatório pode ser gerado de novo a qualquer tempo, sem reprocessar.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")  # sem janela: gera arquivos
import matplotlib.pyplot as plt  # noqa: E402

# Mesma família do relatório (Arial no Word; Liberation Sans, de mesmas medidas, no contêiner).
from matplotlib import font_manager  # noqa: E402

_instaladas = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = [
    f for f in ("Arial", "Liberation Sans", "DejaVu Sans") if f in _instaladas
] or ["sans-serif"]
import numpy as np  # noqa: E402
from scipy.cluster.hierarchy import dendrogram  # noqa: E402

CORES = {
    "Alta": "#1b7837",
    "Média": "#7fbf7b",
    "Baixa": "#e7a33e",
    "Não se Aplica": "#9e9e9e",
    "Não aderente": "#9e9e9e",
}
CORES_GRUPO = ["#3b6fb6", "#d1495b", "#edae49", "#00798c", "#6a4c93", "#8d6a3f"]


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def mapa_perceptual(artefato: dict, titulo: str = "") -> bytes | None:
    """ODS (pontos coloridos pelo grupo) e categorias (losangos) nas 2 primeiras dimensões."""
    linhas, colunas = artefato.get("coordenadas_linhas"), artefato.get("coordenadas_colunas")
    if not linhas or not colunas or len(linhas["colunas"]) < 2:
        return None
    xl = np.array(linhas["valores"], dtype=float)
    xc = np.array(colunas["valores"], dtype=float)
    inercia = artefato.get("percentual_inercia") or [0, 0]
    grupos_cat = artefato.get("grupo_das_categorias") or {}
    centros = artefato.get("centros")
    # grupo de cada ODS: centro mais próximo (as coordenadas do mapa são as 2 primeiras)
    grupos = None
    if centros and len(centros["colunas"]) >= 2:
        c = np.array(centros["valores"], dtype=float)[:, :2]
        grupos = ((xl[:, None, :2] - c[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
    fig, ax = plt.subplots(figsize=(7.5, 5.5))
    ax.axhline(0, color="#bbbbbb", lw=0.8, ls="--")
    ax.axvline(0, color="#bbbbbb", lw=0.8, ls="--")
    # ODS no mesmo ponto ganham um rótulo só ("ODS 2, 4, 5"), para não empilhar texto.
    pontos: dict[tuple[float, float], list[int]] = {}
    for i in range(len(xl)):
        pontos.setdefault((round(xl[i, 0], 3), round(xl[i, 1], 3)), []).append(i)
    for (x, y), indices in pontos.items():
        cor = (
            CORES_GRUPO[grupos[indices[0]] % len(CORES_GRUPO)] if grupos is not None else "#3b6fb6"
        )
        ax.scatter(x, y, s=36 + 8 * (len(indices) - 1), color=cor, zorder=3)
        nomes = [str(linhas["indice"][i]) for i in indices]
        texto = "ODS " + ", ".join(nomes) if len(nomes) <= 6 else f"ODS {', '.join(nomes[:6])}…"
        ax.annotate(
            texto, (x, y), xytext=(5, 4), textcoords="offset points", fontsize=7.5, color="#333333"
        )
    # Categorias: nome sempre ACIMA do losango (os ODS ficam abaixo dos pontos).
    for j, cat in enumerate(colunas["indice"]):
        ax.scatter(
            xc[j, 0],
            xc[j, 1],
            marker="D",
            s=70,
            color=CORES.get(cat, "black"),
            edgecolor="black",
            zorder=4,
        )
        g = grupos_cat.get(cat)
        dy = 9
        ax.annotate(
            f"{cat}" + (f" (grupo {g})" if g else ""),
            (xc[j, 0], xc[j, 1]),
            xytext=(6, dy),
            textcoords="offset points",
            fontsize=8.5,
            weight="bold",
            bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.8},
        )
    ax.set_xlabel(f"Dimensão 1 ({inercia[0]:.1f}% da inércia)")
    ax.set_ylabel(f"Dimensão 2 ({inercia[1]:.1f}% da inércia)")
    ax.set_title(titulo or "Mapa perceptual", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    return _png(fig)


def dendrograma(artefato: dict, titulo: str = "") -> bytes | None:
    """Árvore de Ward (alturas = ganho de inércia), com corte no k escolhido."""
    z, folhas, k = artefato.get("dendrograma"), artefato.get("folhas"), artefato.get("k")
    if not z or not folhas:
        return None
    z = np.array(z, dtype=float)
    alturas = np.sort(z[:, 2])
    corte = None
    if k and 1 < k <= len(alturas):
        corte = (alturas[-k] + alturas[-k + 1]) / 2 if k > 1 else None
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    dendrogram(
        z,
        labels=[f"ODS {f}" for f in folhas],
        ax=ax,
        color_threshold=corte,
        above_threshold_color="#888888",
        leaf_rotation=90,
        leaf_font_size=8,
    )
    if corte:
        ax.axhline(corte, color="#d1495b", ls="--", lw=1)
        ax.text(ax.get_xlim()[1], corte, f" k = {k}", va="center", color="#d1495b", fontsize=9)
    ax.set_ylabel("Ganho de inércia (Ward)")
    ax.set_title(titulo or "Dendrograma", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    return _png(fig)


def mapa_ods_niveis(tabela, titulo: str = "") -> bytes:
    """Matriz rótulo × (entidade, ODS) — linhas = entidades, colunas = ODS."""
    ordem = ["Alta", "Média", "Baixa", "Não aderente"]
    valores = tabela.map(lambda r: ordem.index(r) if r in ordem else np.nan).to_numpy(float)
    from matplotlib.colors import ListedColormap

    cmap = ListedColormap([CORES[r] for r in ordem])
    fig, ax = plt.subplots(
        figsize=(min(1 + 0.45 * tabela.shape[1], 11), min(1 + 0.32 * tabela.shape[0], 14))
    )
    ax.imshow(valores, cmap=cmap, vmin=0, vmax=3, aspect="auto")
    ax.set_xticks(range(tabela.shape[1]), [str(c) for c in tabela.columns], fontsize=8)
    ax.set_yticks(range(tabela.shape[0]), [str(i) for i in tabela.index], fontsize=7)
    ax.set_xlabel("ODS")
    handles = [plt.Rectangle((0, 0), 1, 1, color=CORES[r]) for r in ordem]
    ax.legend(
        handles,
        ordem,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.08),
        ncol=4,
        fontsize=8,
        frameon=False,
    )
    ax.set_title(titulo, fontsize=11)
    return _png(fig)
