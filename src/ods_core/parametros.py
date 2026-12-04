"""Parâmetros metodológicos (gravados junto com cada resultado — §7.3)."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Parametros:
    #: Concordância absoluta mínima entre cada par de respondentes (§6.4).
    corte_concordancia: float = 0.80
    #: Nível de significância do qui-quadrado (§6.5).
    alfa: float = 0.05
    #: Número de tabelas simuladas no p-valor de Monte Carlo (§6.5).
    simulacoes_monte_carlo: int = 10_000
    #: Semente base do gerador aleatório (reprodutibilidade).
    semente: int = 12345
    #: Formato de código de programa aceito na importação, quando não há cadastro.
    padrao_codigo_programa: str = r"^\d{9}$"

    def como_dict(self) -> dict:
        return asdict(self)
