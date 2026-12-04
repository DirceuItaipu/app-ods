"""Pendências do último processamento e suas resoluções (§6.3, §6.4, §7.2)."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.acesso import exigir
from ods_core.banco.auditoria import registrar
from ods_core.banco.modelos import (
    Ciclo,
    Ocorrencia,
    Processamento,
    Programa,
    ProgramaProcessado,
    Resolucao,
    Resposta,
    Usuario,
)


def ultimo_processamento(s: Session, ciclo: Ciclo) -> Processamento | None:
    return s.scalar(
        select(Processamento)
        .where(Processamento.ciclo_id == ciclo.id)
        .order_by(Processamento.id.desc())
    )


def listar_pendencias(s: Session, ciclo: Ciclo) -> pd.DataFrame:
    proc = ultimo_processamento(s, ciclo)
    colunas = ["id", "etapa", "regra", "programa", "texto_programa", "detalhe", "status"]
    if proc is None:
        return pd.DataFrame(columns=colunas)
    linhas = []
    for o in s.scalars(
        select(Ocorrencia).where(
            Ocorrencia.processamento_id == proc.id, Ocorrencia.tipo == "pendencia"
        )
    ):
        r = s.get(Resposta, o.resposta_id) if o.resposta_id else None
        linhas.append(
            {
                "id": o.id,
                "etapa": o.etapa,
                "regra": o.regra,
                "programa": o.programa_codigo,
                "texto_programa": r.programa_texto if r else None,
                "detalhe": o.detalhe,
                "status": o.status,
            }
        )
    return pd.DataFrame(linhas, columns=colunas)


def _resolver(s: Session, ocorrencia_id: int | None, resolucao: str, status: str = "resolvida"):
    if ocorrencia_id:
        o = s.get(Ocorrencia, ocorrencia_id)
        if o:
            o.status, o.resolucao = status, resolucao


def corrigir_codigo(
    s: Session,
    ciclo: Ciclo,
    texto_programa: str,
    codigo: str,
    usuario: Usuario,
    ocorrencia_id: int | None = None,
) -> Resolucao:
    """Associa o texto do programa (como veio no arquivo) a um código cadastrado."""
    exigir(usuario, "resolver_pendencias")
    if (
        s.scalar(select(Programa).where(Programa.ciclo_id == ciclo.id, Programa.codigo == codigo))
        is None
    ):
        raise ValueError(f"Código {codigo!r} não cadastrado neste ciclo.")
    r = Resolucao(
        ciclo_id=ciclo.id,
        tipo="correcao_codigo",
        chave=texto_programa,
        valor=codigo,
        usuario_id=usuario.id,
    )
    s.add(r)
    _resolver(s, ocorrencia_id, f"código corrigido para {codigo}")
    registrar(
        s, "corrigir_codigo", "ciclo", ciclo.id, usuario.id, texto=texto_programa, codigo=codigo
    )
    return r


def aceitar_excecao(
    s: Session,
    ciclo: Ciclo,
    codigo: str,
    justificativa: str,
    usuario: Usuario,
    ocorrencia_id: int | None = None,
) -> Resolucao:
    """Segue sem reenvio apesar da concordância baixa (só administrador; justificativa
    obrigatória)."""
    exigir(usuario, "resolver_pendencias")
    if not (justificativa or "").strip():
        raise ValueError("Justificativa obrigatória.")
    r = Resolucao(
        ciclo_id=ciclo.id,
        tipo="excecao_concordancia",
        chave=codigo,
        justificativa=justificativa.strip(),
        usuario_id=usuario.id,
    )
    s.add(r)
    _resolver(s, ocorrencia_id, f"exceção: {justificativa.strip()}", "excecao")
    registrar(
        s,
        "excecao_concordancia",
        "ciclo",
        ciclo.id,
        usuario.id,
        programa=codigo,
        justificativa=justificativa.strip(),
    )
    return r


def reabrir_para_resposta_conjunta(
    s: Session, ciclo: Ciclo, codigo: str, usuario: Usuario, ocorrencia_id: int | None = None
) -> Resolucao:
    """Concordância baixa: o programa volta à coleta para uma resposta conjunta."""
    exigir(usuario, "resolver_pendencias")
    r = Resolucao(ciclo_id=ciclo.id, tipo="reabertura", chave=codigo, usuario_id=usuario.id)
    s.add(r)
    _resolver(s, ocorrencia_id, "reaberto para resposta conjunta")
    registrar(s, "reabrir_programa", "ciclo", ciclo.id, usuario.id, programa=codigo)
    return r


def ajustes_do_ciclo(s: Session, ciclo: Ciclo) -> tuple[dict[str, str], dict[str, str]]:
    """(correções de código, exceções) ativas, no formato do núcleo (``processar``)."""
    correcoes, excecoes = {}, {}
    for r in s.scalars(
        select(Resolucao).where(Resolucao.ciclo_id == ciclo.id, Resolucao.ativo.is_(True))
    ):
        if r.tipo == "correcao_codigo":
            correcoes[r.chave] = r.valor
        elif r.tipo == "excecao_concordancia":
            excecoes[r.chave] = r.justificativa
    return correcoes, excecoes


def avisos_do_gestor(s: Session, ciclo: Ciclo, usuario: Usuario) -> list[str]:
    """Avisos que aparecem ao gestor (§7.2): reabertura e exclusão por não significância."""
    avisos = []
    meus = {
        p.codigo: p
        for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
        if usuario in p.respondentes
    }
    for r in s.scalars(
        select(Resolucao).where(
            Resolucao.ciclo_id == ciclo.id,
            Resolucao.tipo == "reabertura",
            Resolucao.ativo.is_(True),
        )
    ):
        if r.chave in meus:
            avisos.append(
                f"O programa {r.chave} – {meus[r.chave].nome} foi reaberto: as respostas "
                "dos gestores divergiram. Combine com os demais respondentes e envie "
                "uma resposta conjunta."
            )
    proc = ultimo_processamento(s, ciclo)
    if proc:
        for pp in s.scalars(
            select(ProgramaProcessado).where(
                ProgramaProcessado.processamento_id == proc.id,
                ProgramaProcessado.situacao == "excluido_nao_significativo",
            )
        ):
            if pp.programa_codigo in meus:
                avisos.append(
                    f"A resposta do programa {pp.programa_codigo} não apresentou "
                    "associação estatisticamente significativa e ficou fora do "
                    "resultado. Você pode revisá-la e reenviar enquanto a coleta "
                    "estiver aberta."
                )
    return avisos
