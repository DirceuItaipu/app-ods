"""Autenticação, autorização por perfil e links individuais de acesso (§3, §7.2).

* Senhas com hash Argon2 (argon2id); política mínima; bloqueio após tentativas falhas.
* Permissões checadas no servidor: toda ação de serviço chama ``exigir``.
* Link do gestor: token aleatório (mostrado uma única vez); no banco fica só o
  SHA-256 dele. Vale até o prazo do ciclo e pode ser revogado.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import UTC, datetime, time, timedelta

import pandas as pd
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.auditoria import registrar
from ods_core.banco.modelos import Ciclo, LinkAcesso, Programa, ProgramaGestor, Usuario, agora
from ods_core.constantes import chave_texto

TENTATIVAS_MAXIMAS = 5
BLOQUEIO = timedelta(minutes=15)
#: Sessão expira após este tempo sem uso (aplicado pela interface).
SESSAO_INATIVA = timedelta(minutes=30)
SENHA_MINIMA = 10

_hasher = PasswordHasher()
_HASH_FICTICIO = _hasher.hash("senha-ficticia-para-tempo-constante")

#: Ação → perfis autorizados (o administrador pode tudo).
PERMISSOES: dict[str, set[str]] = {
    "configurar": {"administrador"},
    "gerenciar_usuarios": {"administrador"},
    "gerenciar_ciclo": {"administrador"},
    "importar": {"administrador"},
    "processar": {"administrador"},
    "resolver_pendencias": {"administrador"},
    "revisar": {"administrador"},
    "ver_andamento": {"administrador", "gerencia"},
    "ver_resultados": {"administrador", "gerencia", "leitor", "gestor"},  # gestor: só os seus
    "responder": {"administrador", "gestor"},
}


class ErroAcesso(Exception):
    """Falha de login ou de permissão (mensagem segura para mostrar ao usuário)."""


def _agora() -> datetime:
    return agora()


def _aware(d: datetime | None) -> datetime | None:
    """SQLite devolve datas sem fuso; o app grava sempre em UTC."""
    return d.replace(tzinfo=UTC) if d is not None and d.tzinfo is None else d


# --- Senhas -------------------------------------------------------------------


def problemas_da_senha(senha: str, usuario: Usuario | None = None) -> list[str]:
    erros = []
    if len(senha) < SENHA_MINIMA:
        erros.append(f"ter pelo menos {SENHA_MINIMA} caracteres")
    if not re.search(r"[A-Za-zÀ-ÿ]", senha) or not re.search(r"\d", senha):
        erros.append("ter letras e números")
    if usuario is not None:
        proibidos = {chave_texto(usuario.nome), chave_texto(usuario.email or "")}
        proibidos |= {chave_texto((usuario.email or "").split("@")[0])}
        if chave_texto(senha) in proibidos - {""}:
            erros.append("ser diferente do nome e do e-mail")
    return erros


def definir_senha(
    s: Session, usuario: Usuario, senha: str, por_usuario_id: int | None = None
) -> None:
    erros = problemas_da_senha(senha, usuario)
    if erros:
        raise ErroAcesso("A senha deve " + ", ".join(erros) + ".")
    usuario.senha_hash = _hasher.hash(senha)
    usuario.tentativas_falhas = 0
    usuario.bloqueado_ate = None
    registrar(s, "definir_senha", "usuario", usuario.id, por_usuario_id)


def autenticar(s: Session, email: str, senha: str) -> Usuario:
    """Login por e-mail e senha. Mensagem de erro igual para e-mail ou senha errados."""
    usuario = s.scalar(select(Usuario).where(Usuario.email.ilike((email or "").strip())))
    falha = ErroAcesso("E-mail ou senha incorretos.")
    if usuario is None or not usuario.senha_hash or not usuario.ativo:
        try:  # mesmo custo de tempo, para não revelar se o e-mail existe
            _hasher.verify(_HASH_FICTICIO, senha or "x")
        except VerificationError:
            pass
        registrar(s, "login_falha", "usuario", None, None, email=(email or "")[:80])
        raise falha
    bloqueio = _aware(usuario.bloqueado_ate)
    if bloqueio and bloqueio > _agora():
        registrar(s, "login_bloqueado", "usuario", usuario.id, usuario.id)
        raise ErroAcesso(
            "Acesso temporariamente bloqueado por tentativas incorretas. Tente mais tarde."
        )
    try:
        _hasher.verify(usuario.senha_hash, senha or "")
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        usuario.tentativas_falhas += 1
        if usuario.tentativas_falhas >= TENTATIVAS_MAXIMAS:
            usuario.bloqueado_ate = _agora() + BLOQUEIO
            usuario.tentativas_falhas = 0
        registrar(s, "login_falha", "usuario", usuario.id, usuario.id)
        raise falha from None
    if _hasher.check_needs_rehash(usuario.senha_hash):
        usuario.senha_hash = _hasher.hash(senha)
    usuario.tentativas_falhas = 0
    usuario.bloqueado_ate = None
    registrar(s, "login", "usuario", usuario.id, usuario.id)
    return usuario


# --- Permissões ---------------------------------------------------------------


def pode(usuario: Usuario | None, acao: str) -> bool:
    return bool(usuario and usuario.ativo and usuario.perfil in PERMISSOES.get(acao, set()))


def exigir(usuario: Usuario | None, acao: str) -> None:
    if not pode(usuario, acao):
        raise ErroAcesso("Você não tem permissão para esta ação.")


def gestor_do_programa(s: Session, usuario: Usuario, programa: Programa) -> bool:
    return s.get(ProgramaGestor, (programa.id, usuario.id)) is not None


# --- Links individuais --------------------------------------------------------


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def validade_padrao(ciclo: Ciclo) -> datetime:
    """Fim do dia do prazo de coleta (ou 90 dias, se o ciclo não tiver prazo)."""
    if ciclo.prazo_coleta:
        return datetime.combine(ciclo.prazo_coleta, time(23, 59, 59), tzinfo=UTC)
    return _agora() + timedelta(days=90)


def gerar_link(
    s: Session, ciclo: Ciclo, usuario: Usuario, por_usuario_id: int | None = None
) -> str:
    """Gera um novo token para o gestor (revoga os anteriores do mesmo ciclo)."""
    revogar_links(s, ciclo, usuario, por_usuario_id)
    token = secrets.token_urlsafe(32)
    s.add(
        LinkAcesso(
            ciclo_id=ciclo.id,
            usuario_id=usuario.id,
            token_hash=_hash_token(token),
            valido_ate=validade_padrao(ciclo),
        )
    )
    registrar(s, "gerar_link", "usuario", usuario.id, por_usuario_id, ciclo=ciclo.ano)
    return token


def revogar_links(
    s: Session, ciclo: Ciclo, usuario: Usuario, por_usuario_id: int | None = None
) -> int:
    ativos = s.scalars(
        select(LinkAcesso).where(
            LinkAcesso.ciclo_id == ciclo.id,
            LinkAcesso.usuario_id == usuario.id,
            LinkAcesso.revogado_em.is_(None),
        )
    ).all()
    for link in ativos:
        link.revogado_em = _agora()
    if ativos:
        registrar(s, "revogar_link", "usuario", usuario.id, por_usuario_id, quantidade=len(ativos))
    return len(ativos)


def entrar_por_link(s: Session, token: str) -> tuple[Usuario, Ciclo]:
    link = s.scalar(select(LinkAcesso).where(LinkAcesso.token_hash == _hash_token(token or "")))
    invalido = ErroAcesso(
        "Link inválido, expirado ou revogado. Peça um novo link ao administrador."
    )
    if link is None or link.revogado_em is not None or _aware(link.valido_ate) < _agora():
        registrar(s, "link_recusado", "link_acesso", link.id if link else None, None)
        raise invalido
    usuario = s.get(Usuario, link.usuario_id)
    if not usuario or not usuario.ativo:
        raise invalido
    registrar(s, "login_link", "usuario", usuario.id, usuario.id)
    return usuario, s.get(Ciclo, link.ciclo_id)


def gerar_links_do_ciclo(
    s: Session, ciclo: Ciclo, endereco_app: str, por_usuario_id: int | None = None
) -> pd.DataFrame:
    """Gera links para todos os respondentes do ciclo; devolve a lista para o
    administrador enviar pelo e-mail corporativo (o app não envia e-mails — §7.2)."""
    programas = s.scalars(
        select(Programa).where(Programa.ciclo_id == ciclo.id, Programa.ativo.is_(True))
    ).all()
    por_gestor: dict[int, list[Programa]] = {}
    for p in programas:
        for u in p.respondentes:
            por_gestor.setdefault(u.id, []).append(p)
    linhas = []
    for uid, progs in sorted(por_gestor.items(), key=lambda x: s.get(Usuario, x[0]).nome):
        u = s.get(Usuario, uid)
        token = gerar_link(s, ciclo, u, por_usuario_id)
        linhas.append(
            {
                "gestor": u.nome,
                "email": u.email,
                "programas": "; ".join(f"{p.codigo} – {p.nome}" for p in progs),
                "link": f"{endereco_app.rstrip('/')}/?acesso={token}",
                "valido_ate": validade_padrao(ciclo).date().isoformat(),
            }
        )
    return pd.DataFrame(linhas, columns=["gestor", "email", "programas", "link", "valido_ate"])
