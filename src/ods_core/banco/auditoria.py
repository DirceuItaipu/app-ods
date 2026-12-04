"""Registro na trilha de auditoria (§7.2). Só inclusão — o banco recusa alterações."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ods_core.banco.modelos import Auditoria


def registrar(
    sessao: Session,
    acao: str,
    entidade: str | None = None,
    entidade_id: Any = None,
    usuario_id: int | None = None,
    **detalhe: Any,
) -> None:
    sessao.add(
        Auditoria(
            acao=acao,
            entidade=entidade,
            entidade_id=None if entidade_id is None else str(entidade_id),
            usuario_id=usuario_id,
            detalhe={
                k: (v if isinstance(v, int | float | bool | None) else str(v))
                for k, v in detalhe.items()
            },
        )
    )
