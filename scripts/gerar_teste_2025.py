"""Gera os arquivos FICTÍCIOS do roteiro de testes (ciclo 2025) em ``demo/teste_2025/``.

Uso:
    python scripts/gerar_teste_2025.py

Arquivos:
* ``cadastro_2025.xlsx``          — estrutura (2 diretorias, 3 níveis), gestores e programas
* ``cadastro_2025_com_erros.xlsx`` — deve ser RECUSADO (nada gravado)
* ``respostas_2025.xlsx``          — respostas no modelo de coleta do app
* ``respostas_2025_com_erros.xlsx``— deve ser RECUSADO (nada gravado)

Cada programa exercita uma regra (ver ``PROGRAMAS``). Tudo é determinístico (semente fixa).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
from ods_core.referencia import base_padrao  # noqa: E402

SAIDA = RAIZ / "demo" / "teste_2025"
METAS = list(pd.read_csv(base_padrao() / "metas.csv", dtype=str)["codigo"])
CAT = ["Alta", "Média", "Baixa", "Não se Aplica"]

UNIDADES = [
    ("DTA", "Diretoria de Testes A", "Diretoria", None),
    ("STA1", "Superintendência de Testes A1", "Superintendência", "DTA"),
    ("DEP1", "Departamento de Testes 1", "Departamento", "STA1"),
    ("DEP2", "Departamento de Testes 2", "Departamento", "STA1"),
    ("DTB", "Diretoria de Testes B", "Diretoria", None),
    ("AREB1", "Área de Testes B1", "Área", "DTB"),
]
GESTORES = [(f"Gestor Teste {i:02d}", f"teste{i:02d}@exemplo.org") for i in range(1, 13)]

#: código, nome, unidade, gestor efetivo (nº), respondentes (nºs), orçamento, cenário
PROGRAMAS = [
    ("990000001", "Programa Teste 01 — energia renovável", "DEP1", 1, [1], 850_000, "normal"),
    ("990000002", "Programa Teste 02 — saneamento", "DEP1", 2, [2], 420_000, "normal"),
    ("990000003", "Programa Teste 03 — educação", "DEP2", 3, [3], 300_000, "normal"),
    ("990000004", "Programa Teste 04 — biodiversidade", "DEP2", 4, [4], 610_000, "normal"),
    ("990000005", "Programa Teste 05 — saúde", "AREB1", 5, [5], 270_000, "normal"),
    (
        "990000006",
        "Programa Teste 06 — inclusão",
        "AREB1",
        1,
        [1],
        150_000,
        "gestor_com_2_programas",
    ),
    (
        "990000007",
        "Programa Teste 07 — respostas aleatórias",
        "DEP1",
        6,
        [6],
        90_000,
        "nao_significativo",
    ),
    (
        "990000008",
        "Programa Teste 08 — dois gestores concordam",
        "DEP2",
        7,
        [7, 8],
        500_000,
        "concordancia_alta",
    ),
    (
        "990000009",
        "Programa Teste 09 — dois gestores discordam",
        "DEP2",
        9,
        [9, 10],
        380_000,
        "concordancia_baixa",
    ),
    (
        "990000010",
        "Programa Teste 10 — três gestores, um diverge",
        "AREB1",
        11,
        [11, 12, 2],
        200_000,
        "tres_respondentes",
    ),
    ("990000011", "Programa Teste 11 — nada se aplica", "DEP1", 3, [3], 60_000, "tudo_na"),
    (
        "990000012",
        "Programa Teste 12 — responder pelo app",
        "STA1",
        4,
        [4],
        330_000,
        "sem_resposta",
    ),
]


def padrao(alta=(), media=(), baixa=(), rng=None, ruido=0.0) -> dict[str, str]:
    r = {}
    for m in METAS:
        ods = int(m.split(".")[0])
        cat = (
            "Alta"
            if ods in alta
            else "Média"
            if ods in media
            else "Baixa"
            if ods in baixa
            else "Não se Aplica"
        )
        if rng is not None and rng.random() < ruido:
            cat = CAT[int(rng.integers(0, 4))]
        r[m] = cat
    return r


def alterar(resp: dict, n: int, rng) -> dict:
    novo = dict(resp)
    for m in rng.choice(METAS, size=n, replace=False):
        novo[m] = "Baixa" if novo[m] == "Não se Aplica" else "Não se Aplica"
    return novo


def respostas(rng) -> list[tuple[str, int, dict]]:
    """(código, nº do gestor, respostas) para cada envio do arquivo."""
    base = {
        "990000001": padrao((7,), (9, 13), (12,), rng, 0.04),
        "990000002": padrao((6,), (3, 11), (14, 15), rng, 0.04),
        "990000003": padrao((4,), (5, 10), (8,), rng, 0.04),
        "990000004": padrao((15,), (14, 13), (6,), rng, 0.04),
        "990000005": padrao((3,), (1, 10), (5, 16), rng, 0.04),
        "990000006": padrao((10,), (1, 5), (18,), rng, 0.04),
    }
    envios = [(c, PROGRAMAS[i][3], r) for i, (c, r) in enumerate(base.items())]
    aleatorio = {m: ("Baixa" if rng.random() < 0.15 else "Não se Aplica") for m in METAS}
    envios.append(("990000007", 6, aleatorio))
    p8 = padrao((7, 9), (12,), (13,), rng, 0.03)
    envios += [("990000008", 7, p8), ("990000008", 8, alterar(p8, 10, rng))]
    p9 = padrao((6,), (15,), (14,), rng, 0.03)
    envios += [("990000009", 9, p9), ("990000009", 10, padrao((1, 2), (3,), (4, 5), rng, 0.03))]
    p10 = padrao((11,), (9,), (17,), rng, 0.03)
    envios += [
        ("990000010", 11, p10),
        ("990000010", 12, alterar(p10, 8, rng)),
        ("990000010", 2, alterar(p10, 45, rng)),
    ]
    envios.append(("990000011", 3, dict.fromkeys(METAS, "Não se Aplica")))
    return envios


def planilha_respostas(envios, caminho: Path) -> None:
    linhas = [
        {"programa_codigo": c, "gestor_email": GESTORES[g - 1][1], "orcamento_executado": None, **r}
        for c, g, r in envios
    ]
    cols = ["programa_codigo", "gestor_email", "orcamento_executado", *METAS]
    with pd.ExcelWriter(caminho) as xl:
        pd.DataFrame(linhas, columns=cols).to_excel(xl, sheet_name="respostas", index=False)


def main() -> None:
    rng = np.random.default_rng(2025)
    SAIDA.mkdir(parents=True, exist_ok=True)
    unidades = pd.DataFrame(UNIDADES, columns=["sigla", "nome", "nivel", "sigla_superior"])
    gestores = pd.DataFrame(
        [(n, e, "gestor") for n, e in GESTORES], columns=["nome", "email", "perfil"]
    )
    programas = pd.DataFrame(
        [
            {
                "codigo": c,
                "nome": n,
                "unidade": u,
                "gestor_efetivo_email": GESTORES[g - 1][1],
                "respondentes_emails": "; ".join(GESTORES[x - 1][1] for x in resp),
                "orcamento_oficial": o,
                "ano_execucao": 2025,
                "ativo": True,
            }
            for c, n, u, g, resp, o, _ in PROGRAMAS
        ]
    )
    with pd.ExcelWriter(SAIDA / "cadastro_2025.xlsx") as xl:
        unidades.to_excel(xl, sheet_name="unidades", index=False)
        gestores.to_excel(xl, sheet_name="gestores", index=False)
        programas.to_excel(xl, sheet_name="programas", index=False)

    # Cadastro com erros: código fora do padrão, unidade inexistente, e-mail não listado
    ruins = programas.copy()
    ruins.loc[0, "codigo"] = "12345"
    ruins.loc[1, "unidade"] = "NAO_EXISTE"
    ruins.loc[2, "respondentes_emails"] = "fantasma@exemplo.org"
    with pd.ExcelWriter(SAIDA / "cadastro_2025_com_erros.xlsx") as xl:
        unidades.to_excel(xl, sheet_name="unidades", index=False)
        gestores.to_excel(xl, sheet_name="gestores", index=False)
        ruins.to_excel(xl, sheet_name="programas", index=False)

    envios = respostas(rng)
    planilha_respostas(envios, SAIDA / "respostas_2025.xlsx")
    # Respostas com erros: programa inexistente, valor inválido, meta em branco
    ruins = [list(e) for e in envios[:3]]
    ruins[0][0] = "990009999"
    ruins[1][2] = {**ruins[1][2], METAS[0]: "Talvez"}
    ruins[2][2] = {**ruins[2][2], METAS[5]: None}
    planilha_respostas([tuple(e) for e in ruins], SAIDA / "respostas_2025_com_erros.xlsx")
    print(f"{len(PROGRAMAS)} programas, {len(GESTORES)} gestores, {len(envios)} envios → {SAIDA}")


if __name__ == "__main__":
    main()
