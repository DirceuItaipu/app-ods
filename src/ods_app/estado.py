"""Estado da interface: conexão com o banco, sessão do usuário e utilidades de tela.

Toda verificação de permissão é repetida nos serviços (``ods_core.banco``): a
interface só esconde o que o perfil não pode usar.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

import streamlit as st
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.acesso import SESSAO_INATIVA, ErroAcesso, entrar_por_link, pode
from ods_core.banco.modelos import Ciclo, Organizacao, Usuario
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

ENDERECO_APP = os.environ.get("ODS_ENDERECO_APP", "http://localhost:8501")


@st.cache_resource
def _fabrica():
    motor = criar_motor()
    migrar(motor)
    return fabrica_sessoes(motor)


@contextmanager
def sessao() -> Iterator[Session]:
    """Sessão do banco para uma ação: grava se tudo der certo, desfaz se houver erro."""
    s = _fabrica()()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# --- Sessão do usuário ----------------------------------------------------------


def entrar(usuario: Usuario, ciclo_id: int | None = None, via_link: bool = False) -> None:
    st.session_state.update(
        usuario_id=usuario.id, ciclo_id=ciclo_id, via_link=via_link, ultimo_uso=datetime.now(UTC)
    )


def sair() -> None:
    for chave in list(st.session_state.keys()):
        del st.session_state[chave]


def tratar_link_de_acesso() -> str | None:
    """Entrada pelo link individual (?acesso=token). Remove o token da barra de endereço."""
    token = st.query_params.get("acesso")
    if not token:
        return None
    st.query_params.clear()
    with sessao() as s:  # erro tratado dentro: a recusa fica gravada na auditoria
        try:
            usuario, ciclo = entrar_por_link(s, token)
        except ErroAcesso as e:
            return str(e)
        sair()
        entrar(usuario, ciclo.id, via_link=True)
    return None


def usuario_logado(s: Session) -> Usuario | None:
    uid = st.session_state.get("usuario_id")
    if uid is None:
        return None
    ultimo = st.session_state.get("ultimo_uso")
    if ultimo is None or datetime.now(UTC) - ultimo > SESSAO_INATIVA:
        sair()
        st.session_state["aviso_login"] = "Sua sessão expirou por inatividade. Entre novamente."
        return None
    usuario = s.get(Usuario, uid)
    if usuario is None or not usuario.ativo:
        sair()
        return None
    st.session_state["ultimo_uso"] = datetime.now(UTC)
    return usuario


def exigir_pagina(s: Session, acao: str) -> Usuario:
    """Primeira linha de cada página: garante login e permissão (senão interrompe)."""
    usuario = usuario_logado(s)
    if not pode(usuario, acao):
        st.error("Você não tem permissão para acessar esta página.")
        st.stop()
    return usuario


# --- Organização e ciclo ----------------------------------------------------------


def organizacao(s: Session) -> Organizacao | None:
    return s.scalar(select(Organizacao).order_by(Organizacao.id))


def ciclos(s: Session) -> list[Ciclo]:
    org = organizacao(s)
    if org is None:
        return []
    return list(
        s.scalars(select(Ciclo).where(Ciclo.organizacao_id == org.id).order_by(Ciclo.ano.desc()))
    )


def ciclo_atual(s: Session) -> Ciclo | None:
    """Ciclo escolhido na barra lateral (ou o do link do gestor)."""
    cid = st.session_state.get("ciclo_id")
    if cid is not None:
        c = s.get(Ciclo, cid)
        if c is not None:
            return c
    lista = ciclos(s)
    return lista[0] if lista else None


ESTADOS = {
    "rascunho": "Rascunho",
    "coleta_aberta": "Coleta aberta",
    "coleta_fechada": "Coleta fechada",
    "em_processamento": "Em processamento",
    "em_revisao": "Em revisão",
    "publicado": "Publicado",
    "arquivado": "Arquivado",
}


def valor(v) -> str | None:
    """Texto ou None — trata None, NaN do pandas e textos vazios como ausentes."""
    if v is None or (isinstance(v, float) and v != v):
        return None
    texto = str(v).strip()
    return texto or None


def md(texto) -> str:
    """Texto seguro para st.markdown: evita que '$', '*', '_' etc. virem formatação.

    Aceita qualquer valor; ausentes (None, NaN) viram texto vazio.
    """
    return re.sub(r"([\\$*_`#|<>\[\]])", r"\\\1", valor(texto) or "")
