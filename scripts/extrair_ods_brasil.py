"""Extrai a base de referência (metas e indicadores) da Plataforma ODS Brasil (IBGE).

Uso:
    python scripts/extrair_ods_brasil.py --saida PASTA [--baixar | --json PASTA_JSON]

--baixar     lê https://odsbrasil.gov.br/objetivo/MetadadosAPIMeta?n=1…18 (precisa de internet)
--json       usa arquivos meta_1.json … meta_18.json já baixados

Gera, na pasta de saída, ``objetivos.csv``, ``metas.csv``, ``indicadores.csv`` e
``versao.csv`` (formato de importação do app) e uma planilha ``.xlsx`` para revisão.

Regras (decisões de 04/12/2026, ver docs/decisoes_metodologicas.md):
* um item por meta global (chave = código global); texto exibido = meta nacional;
* metas nacionais desdobradas (ex.: 2.5N1, 2.5N2) aparecem juntas no item da global;
* metas globais sem adaptação nacional entram com o texto global e uma nota;
* metas só nacionais (ODS 18) entram com o próprio código.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
import urllib.request
from datetime import date
from pathlib import Path

URL = "https://odsbrasil.gov.br/objetivo/MetadadosAPIMeta?n={n}"
FONTE = "Plataforma ODS Brasil (IBGE) — https://odsbrasil.gov.br"

NOMES_CURTOS = [
    "Erradicação da Pobreza", "Fome Zero e Agricultura Sustentável", "Saúde e Bem-Estar",
    "Educação de Qualidade", "Igualdade de Gênero", "Água Potável e Saneamento",
    "Energia Limpa e Acessível", "Trabalho Decente e Crescimento Econômico",
    "Indústria, Inovação e Infraestrutura", "Redução das Desigualdades",
    "Cidades e Comunidades Sustentáveis", "Consumo e Produção Responsáveis",
    "Ação Contra a Mudança Global do Clima", "Vida na Água", "Vida Terrestre",
    "Paz, Justiça e Instituições Eficazes", "Parcerias e Meios de Implementação",
    "Igualdade Étnico-Racial",
]  # fmt: skip

# Descrições dos objetivos, como publicadas no script da própria plataforma.
DESCRICOES = [
    "Acabar com a pobreza em todas as suas formas, em todos os lugares",
    "Acabar com a fome, alcançar a segurança alimentar e melhoria da nutrição e promover a "
    "agricultura sustentável",
    "Assegurar uma vida saudável e promover o bem-estar para todos, em todas as idades",
    "Assegurar a educação inclusiva e equitativa e de qualidade, e promover oportunidades de "
    "aprendizagem ao longo da vida para todos",
    "Alcançar a igualdade de gênero e empoderar todas as mulheres e meninas",
    "Garantir disponibilidade e manejo sustentável da água e saneamento para todos",
    "Garantir acesso à energia barata, confiável, sustentável e renovável para todos",
    "Promover o crescimento econômico sustentado, inclusivo e sustentável, emprego pleno e "
    "produtivo, e trabalho decente para todos",
    "Construir infraestrutura resiliente, promover a industrialização inclusiva e sustentável, "
    "e fomentar a inovação",
    "Reduzir a desigualdade dentro dos países e entre eles",
    "Tornar as cidades e os assentamentos humanos inclusivos, seguros, resilientes e sustentáveis",
    "Assegurar padrões de produção e de consumo sustentáveis",
    "Tomar medidas urgentes para combater a mudança do clima e seus impactos (reconhecendo que a "
    "Convenção Quadro das Nações Unidas sobre Mudança do Clima [UNFCCC] é o fórum internacional "
    "intergovernamental primário para negociar a resposta global à mudança do clima)",
    "Conservação e uso sustentável dos oceanos, dos mares e dos recursos marinhos para o "
    "desenvolvimento sustentável",
    "Proteger, recuperar e promover o uso sustentável dos ecossistemas terrestres, gerir de forma "
    "sustentável as florestas, combater a desertificação, deter e reverter a degradação da terra "
    "e deter a perda de biodiversidade",
    "Promover sociedades pacíficas e inclusivas para o desenvolvimento sustentável, proporcionar "
    "o acesso à justiça para todos e construir instituições eficazes, responsáveis e inclusivas "
    "em todos os níveis",
    "Fortalecer os meios de implementação e revitalizar a parceria global para o "
    "desenvolvimento sustentável",
    "Eliminar o racismo e a discriminação étnico-racial contra povos indígenas e "
    "afrodescendentes, especialmente grupos populacionais afetados por múltiplas formas de "
    "discriminação.",
]

_RE_GLOBAL = re.compile(r"^\d{1,2}\.(\d{1,2}|[a-z])$")
_RE_NACIONAL = re.compile(r"^(\d{1,2}\.(?:\d{1,2}|[a-z]))N(\d*)$")
_IGUAL = re.compile(r"\s*\(igual ao global\)\s*", re.IGNORECASE)


def _limpar(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _ordem(codigo: str) -> tuple[int, int, int | str]:
    ods, alvo = codigo.split(".", 1)
    return (int(ods), 0, int(alvo)) if alvo.isdigit() else (int(ods), 1, alvo)


def baixar(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    for n in range(1, 19):
        req = urllib.request.Request(  # noqa: S310 — endereço fixo, https
            URL.format(n=n), headers={"User-Agent": "app-ods (extracao da base ODS Brasil)"}
        )
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310
            (pasta / f"meta_{n}.json").write_bytes(r.read())
        time.sleep(1)


def montar(pasta_json: Path) -> tuple[list[dict], list[dict], list[dict]]:
    objetivos, metas, indicadores = [], [], []
    for n in range(1, 19):
        dados = json.loads((pasta_json / f"meta_{n}.json").read_text(encoding="utf-8"))
        objetivos.append({"ods": n, "nome_curto": NOMES_CURTOS[n - 1],
                          "descricao": DESCRICOES[n - 1]})  # fmt: skip
        globais = {m["numero"]: m for m in dados if _RE_GLOBAL.match(m["numero"])}
        nacionais: dict[str, list[dict]] = {}
        for m in dados:
            r = _RE_NACIONAL.match(m["numero"])
            if r:
                nacionais.setdefault(r.group(1), []).append(m)
        for codigo, g in globais.items():
            nac = sorted(nacionais.get(codigo, []), key=lambda m: m["numero"])
            texto_global = _limpar(g["nome"])
            igual = len(nac) == 1 and bool(_IGUAL.search(nac[0]["nome"] or ""))
            textos_nac = [_limpar(_IGUAL.sub(" ", m["nome"] or "")) for m in nac]
            if n == 18:
                tipo, exibido, nota = "somente_nacional", texto_global, ""
            elif not nac:
                tipo, exibido = "somente_global", texto_global
                nota = "Meta global sem adaptação nacional"
            elif len(nac) == 1:
                tipo, exibido, nota = "nacional", textos_nac[0], ""
            else:
                tipo = "desdobrada"
                exibido = " | ".join(f"{m['numero']}: {t}" for m, t in zip(nac, textos_nac,
                                                                         strict=True))  # fmt: skip
                nota = f"Meta global desdobrada em {len(nac)} metas nacionais"
            metas.append(
                {
                    "codigo": codigo,
                    "ods": n,
                    "codigos_nacionais": "; ".join(m["numero"] for m in nac),
                    "tipo": tipo,
                    "igual_ao_global": igual,
                    "texto_global": texto_global,
                    "texto_nacional": " | ".join(textos_nac),
                    "texto_exibido": exibido,
                    "nota": nota,
                }
            )
            for ind in g["indicadores"]:
                indicadores.append(
                    {
                        "codigo": ind["numero"],
                        "meta": codigo,
                        "tipo": "nacional" if ind["numero"].startswith("P") else "global",
                        "nome": _limpar(ind["nome"]),
                        "status": ind.get("status") or "",
                    }
                )
        for m in dados:  # indicadores pendurados em metas nacionais (se houver)
            r = _RE_NACIONAL.match(m["numero"])
            for ind in m["indicadores"] if r else []:
                indicadores.append(
                    {"codigo": ind["numero"], "meta": r.group(1),
                     "tipo": "nacional" if ind["numero"].startswith("P") else "global",
                     "nome": _limpar(ind["nome"]), "status": ind.get("status") or ""}
                )  # fmt: skip
    metas.sort(key=lambda m: _ordem(m["codigo"]))
    for i, m in enumerate(metas, start=1):
        m["ordem"] = i
    indicadores.sort(key=lambda i: (_ordem(i["meta"]), i["tipo"], i["codigo"]))
    return objetivos, metas, indicadores


def gravar(saida: Path, objetivos, metas, indicadores, data_extracao: str) -> None:
    saida.mkdir(parents=True, exist_ok=True)
    versao = [{"fonte": FONTE, "data_extracao": data_extracao, "objetivos": len(objetivos),
               "metas": len(metas), "indicadores": len(indicadores)}]  # fmt: skip
    tabelas = {"objetivos": objetivos, "metas": metas, "indicadores": indicadores,
               "versao": versao}  # fmt: skip
    for nome, linhas in tabelas.items():
        with open(saida / f"{nome}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(linhas[0]))
            w.writeheader()
            w.writerows(linhas)
    try:
        import pandas as pd

        with pd.ExcelWriter(saida / f"base_ods_brasil_{data_extracao}.xlsx") as xl:
            for nome, linhas in tabelas.items():
                pd.DataFrame(linhas).to_excel(xl, sheet_name=nome, index=False)
    except ImportError:  # pragma: no cover
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", required=True, type=Path)
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--baixar", action="store_true")
    grupo.add_argument("--json", type=Path)
    ap.add_argument("--data", default=date.today().isoformat(), help="data da extração")
    args = ap.parse_args()
    pasta_json = args.json or args.saida / "json"
    if args.baixar:
        baixar(pasta_json)
    objetivos, metas, indicadores = montar(pasta_json)
    gravar(args.saida, objetivos, metas, indicadores, args.data)
    print(f"{len(objetivos)} objetivos, {len(metas)} metas, {len(indicadores)} indicadores")


if __name__ == "__main__":
    main()
