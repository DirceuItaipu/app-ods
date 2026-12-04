"""Linha de comando do App ODS (processamento em lote).

Por enquanto só informa a versão; os comandos de processamento entram a partir da fase 1.
"""

import argparse

from ods_core import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ods",
        description="App de Aderência de Programas aos ODS — linha de comando",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args(argv)
    print(f"App ODS {__version__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
