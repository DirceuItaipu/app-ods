"""Varre TODO o histórico do Git atrás de identificadores reais, antes de publicar.

Uso (no computador do mantenedor, onde estão os dados reais):
    python scripts/verificar_historico.py dados_privados/EXPORT1.xlsx ... --publicados CSV

Procura, em todas as versões de todos os arquivos (inclusive o texto interno dos .xlsx):
códigos de programa, nomes/sobrenomes de gestores, siglas de área e e-mails presentes nos
arquivos reais informados. Mostra só contagens e caminhos — nunca os valores encontrados
nos dados. Saída 0 = nada encontrado; 1 = há o que revisar.
"""

from __future__ import annotations

import argparse
import collections
import io
import os
import re
import subprocess  # nosec B404
import sys
import zipfile
from pathlib import Path

import pandas as pd

# Executável real do git: no macOS, /usr/bin/git é um atalho (xcrun) que falha quando chamado
# por um Python Intel rodando sob Rosetta em Mac Apple Silicon.
GIT = os.environ.get("GIT") or next(
    (
        g
        for g in ("/Library/Developer/CommandLineTools/usr/bin/git", "/opt/homebrew/bin/git")
        if Path(g).exists()
    ),
    "git",
)


def blobs() -> dict[str, str]:
    """{sha: caminho} de todos os arquivos de todas as versões."""
    saida = subprocess.run(
        [GIT, "rev-list", "--all", "--objects"],  # nosec B603 B607
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    caminhos = {}
    for linha in saida.splitlines():
        partes = linha.split(" ", 1)
        if len(partes) == 2:
            caminhos[partes[0]] = partes[1]
    return caminhos


def texto(sha: str) -> str:
    dados = subprocess.run(
        [GIT, "cat-file", "-p", sha],  # nosec B603 B607
        capture_output=True,
        check=True,
    ).stdout
    if dados[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(dados))
            return " ".join(
                z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml")
            )
        except zipfile.BadZipFile:
            return ""
    return dados.decode("utf-8", "ignore")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("exports", nargs="+", help="exports reais do Cognito (.xlsx)")
    ap.add_argument("--publicados", help="CSV publicado de programas (Power BI)")
    ap.add_argument(
        "--permitir-emails",
        nargs="*",
        default=["exemplo.org", "x.org", "anthropic.com", "users.noreply.github.com"],
    )
    args = ap.parse_args()

    programas, gestores, areas = [], [], []
    for f in args.exports:
        df = pd.read_excel(f, dtype=object)
        if not {"ProgramaAção", "Gestor", "ÁreaGestora"} <= set(df.columns):
            print(f"Ignorado (não é export do Cognito): {f}")
            continue
        programas += list(df["ProgramaAção"].dropna())
        gestores += list(df["Gestor"].dropna())
        areas += list(df["ÁreaGestora"].dropna())
    if args.publicados:
        p = pd.read_csv(args.publicados, sep=";", dtype=str, encoding_errors="replace")
        programas += list(p["Programa"].dropna())
        gestores += list(p["Gestor"].dropna())
        areas += list(p["Area"].dropna())
    codigos = set(re.findall(r"\d{5,10}", " ".join(map(str, programas))))
    nomes = {w for g in gestores for w in str(g).split() if len(w) > 3 and w[0].isupper()}
    siglas = {a for a in map(str, areas) if "." in a}

    achados: dict[str, set] = collections.defaultdict(set)
    vistos = blobs()
    for sha, caminho in vistos.items():
        if caminho.endswith(".png"):
            continue
        t = texto(sha)
        if not t:
            continue
        if any(re.search(rf"(?<!\d){c}(?!\d)", t) for c in codigos):
            achados["código de programa real"].add(caminho)
        for n in nomes:
            if re.search(rf"\b{re.escape(n)}\b", t):
                achados["nome/sobrenome presente nos dados"].add(caminho)
        if any(s in t for s in siglas):
            achados["sigla de área real"].add(caminho)
        for e in set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", t)):
            if not e.endswith(tuple(args.permitir_emails)):
                achados["e-mail"].add(caminho)
    print(f"{len(vistos)} objetos no histórico verificados.")
    for tipo, caminhos in sorted(achados.items()):
        print(f"  {tipo}: {len(caminhos)} arquivo(s): {', '.join(sorted(caminhos))}")
    if not achados:
        print("Nada encontrado.")
    print("Atenção: nomes comuns usados em testes fictícios podem coincidir com sobrenomes reais.")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
