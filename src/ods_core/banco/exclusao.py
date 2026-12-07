"""Exclusão de um ciclo inteiro (melhoria M3 dos testes de 2025).

Só o administrador. Antes de apagar, o banco SQLite é copiado (backup automático); a
exclusão fica registrada na trilha de auditoria, que continua sem poder ser apagada.
Ciclos já publicados (ou arquivados) exigem justificativa. Usuários e a base de referência
são da organização e não são apagados.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ods_core.banco.acesso import exigir
from ods_core.banco.auditoria import registrar
from ods_core.banco.modelos import (
    Artefato,
    Ciclo,
    Concordancia,
    CriterioNivel,
    LinkAcesso,
    Ocorrencia,
    Processamento,
    Programa,
    ProgramaGestor,
    ProgramaProcessado,
    Resolucao,
    Resposta,
    RespostaItem,
    ResultadoHistorico,
    ResultadoPrograma,
    ResultadoUnidade,
    Significancia,
    Unidade,
    Usuario,
)


class ErroExclusao(ValueError):
    pass


def exige_justificativa(ciclo: Ciclo) -> bool:
    return (
        ciclo.estado in ("publicado", "arquivado") or ciclo.processamento_publicado_id is not None
    )


def resumo_do_ciclo(s: Session, ciclo: Ciclo) -> dict[str, int]:
    """O que será apagado (para mostrar antes de confirmar)."""

    def contar(modelo) -> int:
        return s.scalar(select(func.count()).select_from(modelo).where(modelo.ciclo_id == ciclo.id))

    return {
        "programas": contar(Programa),
        "unidades": contar(Unidade),
        "respostas": contar(Resposta),
        "processamentos": contar(Processamento),
    }


def excluir_ciclo(
    s: Session,
    ciclo: Ciclo,
    usuario: Usuario,
    ano_digitado: int | str | None,
    justificativa: str | None = None,
    pasta_backup: str | Path | None = "backups",
) -> dict:
    """Apaga o ciclo e tudo o que pertence a ele. Devolve o resumo e o caminho do backup.

    ``ano_digitado`` precisa ser o ano do ciclo (confirmação). Com ``pasta_backup`` e banco
    SQLite, faz o backup antes; se o backup falhar, nada é apagado.
    """
    exigir(usuario, "gerenciar_ciclo")
    if str(ano_digitado or "").strip() != str(ciclo.ano):
        raise ErroExclusao(f"Para confirmar, digite o ano do ciclo ({ciclo.ano}).")
    justificativa = (justificativa or "").strip()
    if exige_justificativa(ciclo) and not justificativa:
        raise ErroExclusao("Ciclo publicado: a justificativa é obrigatória.")
    resumo = resumo_do_ciclo(s, ciclo)

    copia = None
    if pasta_backup is not None and s.get_bind().dialect.name == "sqlite":
        from ods_core.banco.sessao import backup

        s.flush()
        copia = backup(s.get_bind(), pasta_backup)

    cid = ciclo.id
    procs = select(Processamento.id).where(Processamento.ciclo_id == cid)
    resps = select(Resposta.id).where(Resposta.ciclo_id == cid)
    progs = select(Programa.id).where(Programa.ciclo_id == cid)
    s.execute(update(Ciclo).where(Ciclo.id == cid).values(processamento_publicado_id=None))
    for modelo in (Artefato, ResultadoUnidade, ResultadoPrograma, Significancia, Concordancia,
                   ProgramaProcessado, Ocorrencia):  # fmt: skip
        s.execute(delete(modelo).where(modelo.processamento_id.in_(procs)))
    s.execute(delete(Processamento).where(Processamento.ciclo_id == cid))
    s.execute(delete(RespostaItem).where(RespostaItem.resposta_id.in_(resps)))
    s.execute(delete(Resposta).where(Resposta.ciclo_id == cid))
    for modelo in (Resolucao, ResultadoHistorico, LinkAcesso, CriterioNivel):
        s.execute(delete(modelo).where(modelo.ciclo_id == cid))
    s.execute(delete(ProgramaGestor).where(ProgramaGestor.programa_id.in_(progs)))
    s.execute(delete(Programa).where(Programa.ciclo_id == cid))
    s.execute(update(Unidade).where(Unidade.ciclo_id == cid).values(pai_id=None))
    s.execute(delete(Unidade).where(Unidade.ciclo_id == cid))
    registrar(
        s, "excluir_ciclo", "ciclo", cid, usuario.id, ano=ciclo.ano, estado=ciclo.estado,
        justificativa=justificativa or None, backup=copia.name if copia else None, **resumo,
    )  # fmt: skip
    s.execute(delete(Ciclo).where(Ciclo.id == cid))
    s.expire_all()
    return {**resumo, "backup": copia}
