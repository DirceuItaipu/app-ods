"""Bases de referência ODS Brasil distribuídas com o app (dados públicos do IBGE).

Cada subpasta é uma extração (``ods_brasil_AAAA-MM-DD``) gerada por
``scripts/extrair_ods_brasil.py`` e revisada pelo mantenedor antes da inclusão.
"""

from pathlib import Path

PASTA = Path(__file__).parent


def bases_disponiveis() -> list[Path]:
    return sorted(p for p in PASTA.iterdir() if p.is_dir() and p.name.startswith("ods_brasil_"))


def base_padrao() -> Path:
    """A extração mais recente."""
    return bases_disponiveis()[-1]
