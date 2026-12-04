"""Extrai os critérios por nível (Alta, Média, Baixa, Não se Aplica) de um formulário
público do Cognito Forms no formato do questionário ODS (ciclos 2023–2024).

Uso:
    python scripts/extrair_criterios_cognito.py DEFINICAO SAIDA.csv

DEFINICAO é a resposta (gzip ou texto) de
``https://www.cognitoforms.com/svc/load-form/form-def/<chave>/<número>``,
o endereço que a página pública do formulário consulta ao abrir.

O script NÃO executa o JavaScript do Cognito: lê como dados o modelo HTML embutido,
em que cada meta é um campo de escolha seguido dos blocos de critério que aparecem
conforme o nível escolhido ("<strong>Alta</strong>: …").
"""

from __future__ import annotations

import csv
import gzip
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ods_core.metas import codigo_meta_da_coluna, ordenar_metas  # noqa: E402

NIVEIS = {"alta": "Alta", "media": "Média", "média": "Média", "baixa": "Baixa",
          "nao se aplica": "Não se Aplica", "não se aplica": "Não se Aplica"}  # fmt: skip
_TOKEN = re.compile(
    r"<c-section source='([^']+)'|<c-field\s+source='([^']+)'|<c-content content='([^']*)'"
)
_ROTULO = re.compile(r"^\s*(Alta|Média|Media|Baixa|Não se Aplica)\s*[:\-–]\s*", re.IGNORECASE)


def ler_definicao(caminho: Path) -> str:
    bruto = caminho.read_bytes()
    return (gzip.decompress(bruto) if bruto[:2] == b"\x1f\x8b" else bruto).decode("utf-8")


def modelo_html(definicao: str) -> str:
    """3º argumento da chamada final do script (o modelo HTML, em JSON)."""
    pos = definicao.rfind("})(") + 3
    dec = json.JSONDecoder()
    args = []
    for _ in range(3):
        while definicao[pos] in " ,\n\t\r":
            pos += 1
        valor, pos = dec.raw_decode(definicao, pos)
        args.append(valor)
    return args[2]


def texto_limpo(fragmento: str) -> str:
    h = html.unescape(fragmento)
    h = re.sub(r"<br\s*/?>|</p>|</address>", " \n", h)
    t = html.unescape(re.sub(r"<[^>]+>", "", h)).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\s*\n\s*", "\n", t).strip()


def extrair(definicao: str) -> dict[str, dict[str, str]]:
    secao = campo = None
    criterios: dict[str, dict[str, str]] = {}
    for m in _TOKEN.finditer(modelo_html(definicao)):
        if m.group(1):
            secao = m.group(1)
        elif m.group(2):
            campo = m.group(2)
        else:
            texto = texto_limpo(m.group(3))
            r = _ROTULO.match(texto)
            if not (r and secao and campo):
                continue
            meta = codigo_meta_da_coluna(f"{secao}__{campo.lstrip('_')}")
            if meta:
                nivel = NIVEIS[r.group(1).lower()]
                criterios.setdefault(meta, {})[nivel] = texto[r.end() :].strip()
    return criterios


def main() -> None:
    origem, saida = Path(sys.argv[1]), Path(sys.argv[2])
    criterios = extrair(ler_definicao(origem))
    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["meta", "Alta", "Média", "Baixa", "Não se Aplica"])
        for meta in ordenar_metas(criterios):
            c = criterios[meta]
            w.writerow([meta] + [c.get(n, "") for n in ("Alta", "Média", "Baixa", "Não se Aplica")])
    print(f"{len(criterios)} metas, {sum(len(c) for c in criterios.values())} critérios")


if __name__ == "__main__":
    main()
