"""Referências distribuídas com o app.

* ``ods_brasil_AAAA-MM-DD/``: base ODS Brasil (dados públicos do IBGE), gerada por
  ``scripts/extrair_ods_brasil.py`` e revisada pelo mantenedor antes da inclusão;
* ``criterios_padrao/``: critérios por nível (padrão de fábrica, §5.1) — textos do
  formulário 2024, extraídos por ``scripts/extrair_criterios_cognito.py``, com as
  correções da §5.1 e os critérios do ODS 18 (decisão M16).
"""

from pathlib import Path

PASTA = Path(__file__).parent


def bases_disponiveis() -> list[Path]:
    return sorted(p for p in PASTA.iterdir() if p.is_dir() and p.name.startswith("ods_brasil_"))


def base_padrao() -> Path:
    """A extração mais recente."""
    return bases_disponiveis()[-1]


def criterios_padrao() -> Path:
    """Arquivo de critérios padrão mais recente."""
    return sorted((PASTA / "criterios_padrao").glob("criterios_*.csv"))[-1]
