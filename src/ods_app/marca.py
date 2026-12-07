"""Identidade visual do app: roda colorida dos ODS, logo do menu e régua de ícones.

A roda é desenho próprio (não é o logotipo oficial da ONU): 18 fatias nas cores dos ODS —
as 17 da Agenda 2030 e a do ODS 18 (Igualdade Étnico-Racial), adotado pelo Brasil.
A régua usa os ícones oficiais, obtidos no site ODS Brasil (ver static/ods/LEIA-ME.md).
"""

from math import cos, radians, sin
from pathlib import Path

#: Cores oficiais dos ODS 1–17 (guia de identidade visual da ONU) e a do ODS 18 (tirada do ícone).
CORES_ODS = [
    "#E5243B", "#DDA63A", "#4C9F38", "#C5192D", "#FF3A21", "#26BDE2",
    "#FCC30B", "#A21942", "#FD6925", "#DD1367", "#FD9D24", "#BF8B2E",
    "#3F7E44", "#0A97D9", "#56C02B", "#00689D", "#19486A", "#6C321A",
]  # fmt: skip

AZUL = "#3B6FB6"
AZUL_CLARO = "#3FA2DB"


def _ponto(cx: float, cy: float, r: float, graus: float) -> str:
    a = radians(graus - 90)  # começa no topo, sentido horário
    return f"{cx + r * cos(a):.2f},{cy + r * sin(a):.2f}"


def _fatias(cx: float, cy: float, raio: float, interno: float = 0.5, folga: float = 1.5) -> str:
    """Caminhos SVG das fatias da roda, centrada em (cx, cy)."""
    ri = raio * interno
    passo = 360 / len(CORES_ODS)
    partes = []
    for i, cor in enumerate(CORES_ODS):
        a0, a1 = i * passo + folga / 2, (i + 1) * passo - folga / 2
        d = (
            f"M{_ponto(cx, cy, raio, a0)} A{raio},{raio} 0 0 1 {_ponto(cx, cy, raio, a1)} "
            f"L{_ponto(cx, cy, ri, a1)} A{ri},{ri} 0 0 0 {_ponto(cx, cy, ri, a0)} Z"
        )
        partes.append(f'<path d="{d}" fill="{cor}"/>')
    return "".join(partes)


def roda(tamanho: int = 64) -> str:
    """Só a roda (ícone do menu recolhido e da aba do navegador)."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tamanho}" height="{tamanho}" '
        f'viewBox="0 0 100 100" role="img" aria-label="ODS">{_fatias(50, 50, 48)}</svg>'
    )


def logo_menu() -> str:
    """Roda + "App ODS", para o topo do menu lateral."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="48" viewBox="0 0 200 48" '
        'role="img" aria-label="App ODS">'
        f"{_fatias(24, 24, 23)}"
        f'<text x="56" y="35" font-family="Source Sans Pro, Helvetica, Arial, sans-serif" '
        'font-size="30" '
        f'font-weight="700" fill="{AZUL}">App <tspan fill="{AZUL_CLARO}">ODS</tspan></text>'
        "</svg>"
    )


#: Endereço dos ícones oficiais (src/ods_app/static/ods/), servidos pelo Streamlit.
ICONES = "app/static/ods"


def icone(ods: int) -> str:
    """Endereço do ícone oficial de um ODS (1–18)."""
    return f"{ICONES}/{ods:02d}.png"


def arquivo_icone(ods: int) -> Path:
    """Arquivo do ícone oficial de um ODS (1–18), para st.image."""
    return Path(__file__).parent / "static" / "ods" / f"{ods:02d}.png"


def faixa_topo() -> str:
    """Régua com os 18 ícones oficiais dos ODS, em uma linha, no topo das páginas."""
    imagens = "".join(
        f'<img src="{icone(n)}" alt="ODS {n}" title="ODS {n}" '
        'style="width:100%;aspect-ratio:1;display:block;border-radius:2px">'
        for n in range(1, len(CORES_ODS) + 1)
    )
    return (
        '<div style="display:grid;grid-template-columns:repeat(18,minmax(0,64px));'
        f'gap:4px;margin:0 0 4px 0">{imagens}</div>'
    )
