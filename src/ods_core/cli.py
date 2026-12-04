"""Linha de comando do App ODS (processamento em lote).

ods --version
ods resumo ARQUIVO.xlsx     # processa um export do Cognito e mostra só contagens
"""

from __future__ import annotations

import argparse

from ods_core import __version__


def _resumo(caminho: str) -> int:
    from ods_core.leitura import ler_export_cognito
    from ods_core.pipeline import processar

    resultado = processar(ler_export_cognito(caminho))
    resp = resultado.limpeza.respostas
    print(f"Respostas lidas: {len(resp)}  |  metas: {resultado.limpeza.itens.shape[1]}")
    print("\nSituação das respostas após a limpeza:")
    for situacao, n in resp["situacao"].value_counts().items():
        print(f"  {situacao:<12} {n:>4}")
    prog = resultado.programas
    if not prog.empty:
        print("\nProgramas por decisão de concordância:")
        for decisao, n in prog["decisao"].value_counts().items():
            print(f"  {decisao:<26} {n:>4}")
        print("\nProgramas por situação final:")
        for situacao, n in prog["situacao"].value_counts().items():
            print(f"  {situacao:<26} {n:>4}")
    oc = resultado.ocorrencias
    if not oc.empty:
        print("\nOcorrências (etapa / regra / tipo):")
        contagem = oc.groupby(["etapa", "regra", "tipo"], sort=False).size()
        for (etapa, regra, tipo), n in contagem.items():
            print(f"  {etapa:<13} {regra:<22} {tipo:<13} {n:>4}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ods",
        description="App de Aderência de Programas aos ODS — linha de comando",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="comando")
    p_resumo = sub.add_parser("resumo", help="processa um export do Cognito e mostra contagens")
    p_resumo.add_argument("arquivo")
    args = parser.parse_args(argv)

    if args.comando == "resumo":
        return _resumo(args.arquivo)
    print(f"App ODS {__version__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
