"""Registro das ocorrências de cada etapa (log da limpeza, pendências, alertas...)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

#: normalizacao — valor corrigido automaticamente
#: alerta       — segue o processamento, mas merece revisão
#: pendencia    — bloqueia até o administrador resolver
#: descarte     — resposta retirada do processamento
#: exclusao     — programa retirado do resultado (não significativo)
#: informacao   — registro de decisão (ex.: exceção justificada)
TIPOS = ("normalizacao", "alerta", "pendencia", "descarte", "exclusao", "informacao")


@dataclass(frozen=True)
class Ocorrencia:
    etapa: str
    regra: str
    tipo: str
    detalhe: str
    resposta_id: str | None = None
    programa: str | None = None

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS:
            raise ValueError(f"tipo de ocorrência inválido: {self.tipo!r}")


def para_dataframe(ocorrencias: list[Ocorrencia]) -> pd.DataFrame:
    colunas = ["etapa", "regra", "tipo", "detalhe", "resposta_id", "programa"]
    return pd.DataFrame([asdict(o) for o in ocorrencias], columns=colunas)
