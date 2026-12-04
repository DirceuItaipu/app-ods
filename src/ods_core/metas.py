"""Códigos de metas ODS: extração a partir dos cabeçalhos do formulário e ordenação."""

from __future__ import annotations

import re
from collections.abc import Iterable

#: Número de metas globais por ODS (Agenda 2030; ODS 18 é nacional e não tem metas globais).
METAS_POR_ODS: dict[int, int] = {
    1: 7, 2: 8, 3: 13, 4: 10, 5: 9, 6: 8, 7: 5, 8: 12, 9: 8,
    10: 10, 11: 10, 12: 11, 13: 5, 14: 10, 15: 12, 16: 12, 17: 19,
}  # fmt: skip

_RE_COLUNA = re.compile(r"^Objetivo(\d{1,2})[^_]*__(.+)$")
_RE_SUFIXO = re.compile(r"^(\d{1,2}|[a-z])(?=[^a-z0-9])")


def codigo_meta_da_coluna(nome_coluna: str) -> str | None:
    """Extrai o código da meta de um cabeçalho do export do Cognito.

    Exemplos: ``Objetivo8…__810Fortalecer…`` → ``"8.10"``;
    ``Objetivo1…__1aGarantir…`` → ``"1.a"``. Devolve ``None`` se não for coluna de meta.
    """
    m = _RE_COLUNA.match(str(nome_coluna))
    if not m:
        return None
    ods, resto = m.group(1), m.group(2)
    if not resto.startswith(ods):
        return None
    s = _RE_SUFIXO.match(resto[len(ods) :])
    if not s:
        return None
    return f"{int(ods)}.{s.group(1)}"


def ods_da_meta(codigo: str) -> int:
    """``"8.10"`` → ``8``."""
    return int(codigo.split(".", 1)[0])


def _chave_ordenacao(codigo: str) -> tuple[int, int, int | str]:
    ods, alvo = codigo.split(".", 1)
    # Metas numéricas (1.1, 1.2…) vêm antes das de implementação (1.a, 1.b…).
    return (int(ods), 0, int(alvo)) if alvo.isdigit() else (int(ods), 1, alvo)


def ordenar_metas(codigos: Iterable[str]) -> list[str]:
    return sorted(codigos, key=_chave_ordenacao)
