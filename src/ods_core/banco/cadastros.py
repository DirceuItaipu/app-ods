"""Cadastros por ciclo (§6.1): organização, ciclo, estrutura, gestores e programas.

Inclui a cópia de um ciclo para o seguinte e a importação/exportação dos
cadastros em Excel (modelo gerado pelo app; arquivos fora do padrão são recusados).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.auditoria import registrar
from ods_core.banco.modelos import (
    ESTADOS_CICLO,
    PERFIS,
    Ciclo,
    CriterioNivel,
    CriterioPadrao,
    Organizacao,
    Programa,
    ProgramaGestor,
    Unidade,
    Usuario,
)
from ods_core.cadastro import Cadastro
from ods_core.constantes import chave_texto
from ods_core.parametros import Parametros

# Transições permitidas do ciclo (§4). Reabertura para resposta conjunta volta à coleta.
TRANSICOES = {
    "rascunho": {"coleta_aberta"},
    "coleta_aberta": {"coleta_fechada"},
    "coleta_fechada": {"coleta_aberta", "em_processamento"},
    "em_processamento": {"coleta_aberta", "em_revisao"},
    "em_revisao": {"em_processamento", "publicado"},
    "publicado": {"arquivado", "em_revisao"},
    "arquivado": set(),
}


class ErroCadastro(ValueError):
    pass


# --- Organização, usuários e ciclo -------------------------------------------


def criar_organizacao(s: Session, nome: str, idioma="pt-BR", moeda="USD", usuario_id=None):
    org = Organizacao(nome=nome, idioma=idioma, moeda=moeda)
    s.add(org)
    s.flush()
    registrar(s, "criar_organizacao", "organizacao", org.id, usuario_id, nome=nome)
    return org


def obter_ou_criar_usuario(
    s: Session, org: Organizacao, nome: str, email: str | None = None, perfil: str = "gestor"
) -> Usuario:
    """Procura pelo e-mail; sem e-mail, pelo nome (sem acentos/maiúsculas)."""
    if perfil not in PERFIS:
        raise ErroCadastro(f"perfil inválido: {perfil}")
    usuarios = s.scalars(select(Usuario).where(Usuario.organizacao_id == org.id)).all()
    if email:
        achado = next((u for u in usuarios if (u.email or "").lower() == email.lower()), None)
    else:
        achado = next((u for u in usuarios if chave_texto(u.nome) == chave_texto(nome)), None)
    if achado:
        return achado
    u = Usuario(organizacao_id=org.id, nome=" ".join(nome.split()), email=email, perfil=perfil)
    s.add(u)
    s.flush()
    return u


def criar_ciclo(
    s: Session,
    org: Organizacao,
    ano: int,
    parametros: Parametros | None = None,
    ref_versao_id: int | None = None,
    prazo_coleta: date | None = None,
    usuario_id: int | None = None,
) -> Ciclo:
    """Novo ciclo em rascunho; os critérios padrão da organização são copiados para ele."""
    ciclo = Ciclo(
        organizacao_id=org.id,
        ano=ano,
        parametros=(parametros or Parametros()).como_dict(),
        ref_versao_id=ref_versao_id,
        prazo_coleta=prazo_coleta,
    )
    s.add(ciclo)
    s.flush()
    for c in s.scalars(select(CriterioPadrao).where(CriterioPadrao.organizacao_id == org.id)):
        s.add(
            CriterioNivel(
                ciclo_id=ciclo.id, meta_codigo=c.meta_codigo, nivel=c.nivel, texto=c.texto
            )
        )
    registrar(s, "criar_ciclo", "ciclo", ciclo.id, usuario_id, ano=ano)
    return ciclo


def mudar_estado(s: Session, ciclo: Ciclo, novo: str, usuario_id: int | None = None) -> None:
    if novo not in ESTADOS_CICLO:
        raise ErroCadastro(f"estado inválido: {novo}")
    if novo not in TRANSICOES[ciclo.estado]:
        raise ErroCadastro(f"transição não permitida: {ciclo.estado} → {novo}")
    registrar(s, "mudar_estado", "ciclo", ciclo.id, usuario_id, de=ciclo.estado, para=novo)
    ciclo.estado = novo


# --- Estrutura e programas ----------------------------------------------------


def adicionar_unidade(
    s: Session, ciclo: Ciclo, sigla: str, nome: str, nivel: str, sigla_pai: str | None = None
) -> Unidade:
    pai = None
    if sigla_pai:
        pai = s.scalar(
            select(Unidade).where(Unidade.ciclo_id == ciclo.id, Unidade.sigla == sigla_pai)
        )
        if pai is None:
            raise ErroCadastro(f"unidade superior {sigla_pai!r} não cadastrada")
    u = Unidade(
        ciclo_id=ciclo.id, sigla=sigla, nome=nome, nivel=nivel, pai_id=pai.id if pai else None
    )
    s.add(u)
    s.flush()
    return u


def adicionar_programa(
    s: Session,
    ciclo: Ciclo,
    codigo: str,
    nome: str,
    unidade: Unidade | None = None,
    gestor_efetivo: Usuario | None = None,
    respondentes: list[Usuario] | None = None,
    orcamento_oficial: float | None = None,
    ano_execucao: int | None = None,
    ativo: bool = True,
) -> Programa:
    p = Programa(
        ciclo_id=ciclo.id,
        codigo=codigo,
        nome=nome,
        unidade_id=unidade.id if unidade else None,
        gestor_efetivo_id=gestor_efetivo.id if gestor_efetivo else None,
        orcamento_oficial=orcamento_oficial,
        ano_execucao=ano_execucao,
        ativo=ativo,
    )
    s.add(p)
    s.flush()
    todos = list(respondentes or [])
    if gestor_efetivo and gestor_efetivo not in todos:
        todos.insert(0, gestor_efetivo)
    for u in todos:
        s.add(ProgramaGestor(programa_id=p.id, usuario_id=u.id))
    s.flush()
    return p


def copiar_ciclo(s: Session, origem: Ciclo, novo_ano: int, usuario_id: int | None = None) -> Ciclo:
    """Copia estrutura, programas, respondentes, parâmetros e critérios para um novo ciclo."""
    org = s.get(Organizacao, origem.organizacao_id)
    novo = Ciclo(
        organizacao_id=org.id,
        ano=novo_ano,
        parametros=dict(origem.parametros),
        ref_versao_id=origem.ref_versao_id,
    )
    s.add(novo)
    s.flush()
    mapa: dict[int, Unidade] = {}
    pendentes = list(s.scalars(select(Unidade).where(Unidade.ciclo_id == origem.id)))
    while pendentes:  # pais antes dos filhos
        prontas = [u for u in pendentes if u.pai_id is None or u.pai_id in mapa]
        if not prontas:
            raise ErroCadastro("estrutura com ciclo de dependência")
        for u in prontas:
            c = Unidade(
                ciclo_id=novo.id,
                sigla=u.sigla,
                nome=u.nome,
                nivel=u.nivel,
                pai_id=mapa[u.pai_id].id if u.pai_id else None,
            )
            s.add(c)
            s.flush()
            mapa[u.id] = c
            pendentes.remove(u)
    for p in s.scalars(select(Programa).where(Programa.ciclo_id == origem.id)):
        adicionar_programa(
            s,
            novo,
            p.codigo,
            p.nome,
            mapa.get(p.unidade_id),
            p.gestor_efetivo,
            list(p.respondentes),
            float(p.orcamento_oficial) if p.orcamento_oficial else None,
            None,
            p.ativo,
        )
    for c in s.scalars(select(CriterioNivel).where(CriterioNivel.ciclo_id == origem.id)):
        s.add(
            CriterioNivel(ciclo_id=novo.id, meta_codigo=c.meta_codigo, nivel=c.nivel, texto=c.texto)
        )
    registrar(s, "copiar_ciclo", "ciclo", novo.id, usuario_id, origem=origem.ano, ano=novo_ano)
    return novo


def cadastro_do_ciclo(s: Session, ciclo: Ciclo) -> Cadastro:
    """Converte o cadastro do banco no formato usado pelo núcleo metodológico."""
    programas = list(s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id)))
    usuarios = s.scalars(select(Usuario).where(Usuario.organizacao_id == ciclo.organizacao_id))
    return Cadastro(
        gestores=[u.nome for u in usuarios],
        gestor_efetivo={p.codigo: p.gestor_efetivo.nome for p in programas if p.gestor_efetivo},
        orcamento_oficial={
            p.codigo: float(p.orcamento_oficial)
            for p in programas
            if p.orcamento_oficial is not None
        },
        codigos_validos={p.codigo for p in programas if p.ativo} or None,
    )


# --- Excel (modelo do app) ----------------------------------------------------

MODELO = {
    "unidades": ["sigla", "nome", "nivel", "sigla_superior"],
    "gestores": ["nome", "email", "perfil"],
    "programas": [
        "codigo",
        "nome",
        "unidade",
        "gestor_efetivo_email",
        "respondentes_emails",
        "orcamento_oficial",
        "ano_execucao",
        "ativo",
    ],
}


@dataclass
class RelatorioImportacao:
    erros: list[str] = field(default_factory=list)
    unidades: int = 0
    gestores: int = 0
    programas: int = 0

    @property
    def ok(self) -> bool:
        return not self.erros


def exportar_cadastro_excel(s: Session, ciclo: Ciclo | None, caminho: str | Path) -> None:
    """Gera o modelo de cadastro (vazio, ou preenchido com o ciclo informado)."""
    dados = {aba: pd.DataFrame(columns=cols) for aba, cols in MODELO.items()}
    if ciclo is not None:
        unidades = list(s.scalars(select(Unidade).where(Unidade.ciclo_id == ciclo.id)))
        por_id = {u.id: u for u in unidades}
        dados["unidades"] = pd.DataFrame(
            [
                [u.sigla, u.nome, u.nivel, por_id[u.pai_id].sigla if u.pai_id else None]
                for u in unidades
            ],
            columns=MODELO["unidades"],
        )
        programas = list(s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id)))
        gestores = {u.id: u for p in programas for u in p.respondentes}
        dados["gestores"] = pd.DataFrame(
            [[u.nome, u.email, u.perfil] for u in gestores.values()], columns=MODELO["gestores"]
        )
        dados["programas"] = pd.DataFrame(
            [
                [
                    p.codigo,
                    p.nome,
                    p.unidade.sigla if p.unidade else None,
                    p.gestor_efetivo.email if p.gestor_efetivo else None,
                    "; ".join(u.email or "" for u in p.respondentes),
                    float(p.orcamento_oficial) if p.orcamento_oficial is not None else None,
                    p.ano_execucao,
                    p.ativo,
                ]
                for p in programas
            ],
            columns=MODELO["programas"],
        )
    with pd.ExcelWriter(caminho) as xl:
        for aba, df in dados.items():
            df.to_excel(xl, sheet_name=aba, index=False)


def _texto(v) -> str | None:
    return None if pd.isna(v) or str(v).strip() == "" else " ".join(str(v).split())


def importar_cadastro_excel(
    s: Session, ciclo: Ciclo, caminho: str | Path, usuario_id: int | None = None
) -> RelatorioImportacao:
    """Importa o modelo de cadastro. Qualquer erro → nada é gravado (relatório de erros)."""
    rel = RelatorioImportacao()
    try:
        abas = pd.read_excel(caminho, sheet_name=None, dtype=object)
    except Exception as e:  # arquivo ilegível
        rel.erros.append(f"arquivo ilegível: {e}")
        return rel
    for aba, cols in MODELO.items():
        if aba not in abas:
            rel.erros.append(f"aba ausente: {aba}")
        elif missing := [c for c in cols if c not in abas[aba].columns]:
            rel.erros.append(f"aba {aba}: colunas ausentes: {', '.join(missing)}")
    if rel.erros:
        return rel

    org = s.get(Organizacao, ciclo.organizacao_id)
    und, ges, prog = abas["unidades"], abas["gestores"], abas["programas"]
    siglas = [_texto(x) for x in und["sigla"]]
    emails = [(_texto(x) or "").lower() for x in ges["email"]]
    for i, (sig, sup) in enumerate(zip(siglas, und["sigla_superior"], strict=True), start=2):
        if not sig:
            rel.erros.append(f"unidades linha {i}: sigla vazia")
        if _texto(sup) and _texto(sup) not in siglas:
            rel.erros.append(f"unidades linha {i}: unidade superior {_texto(sup)!r} não listada")
    if len(set(siglas)) != len(siglas):
        rel.erros.append("unidades: siglas repetidas")
    for i, (nome, perfil) in enumerate(zip(ges["nome"], ges["perfil"], strict=True), start=2):
        if not _texto(nome):
            rel.erros.append(f"gestores linha {i}: nome vazio")
        if (_texto(perfil) or "gestor") not in PERFIS:
            rel.erros.append(f"gestores linha {i}: perfil inválido {perfil!r}")
    codigos = [_texto(x) for x in prog["codigo"]]
    if len(set(codigos)) != len(codigos):
        rel.erros.append("programas: códigos repetidos")
    padrao = Parametros(
        **{k: v for k, v in ciclo.parametros.items() if k in Parametros.__dataclass_fields__}
    ).padrao_codigo_programa

    for i, linha in enumerate(prog.itertuples(index=False), start=2):
        if not codigos[i - 2] or not re.match(padrao, codigos[i - 2]):
            rel.erros.append(f"programas linha {i}: código inválido {codigos[i - 2]!r}")
        if _texto(linha.unidade) and _texto(linha.unidade) not in siglas:
            rel.erros.append(f"programas linha {i}: unidade {_texto(linha.unidade)!r} não listada")
        ref = [(_texto(linha.gestor_efetivo_email) or "").lower()]
        ref += [e.strip().lower() for e in str(_texto(linha.respondentes_emails) or "").split(";")]
        for e in filter(None, ref):
            if e not in emails:
                rel.erros.append(f"programas linha {i}: gestor {e!r} não listado na aba gestores")
        orc = linha.orcamento_oficial
        if not pd.isna(orc):
            try:
                float(orc)
            except (TypeError, ValueError):
                rel.erros.append(f"programas linha {i}: orçamento inválido {orc!r}")
    if rel.erros:
        return rel

    # Gravação (só depois de validar tudo)
    unidades: dict[str, Unidade] = {}
    restantes = list(und.itertuples(index=False))
    while restantes:
        prontas = [
            u
            for u in restantes
            if not _texto(u.sigla_superior) or _texto(u.sigla_superior) in unidades
        ]
        if not prontas:
            rel.erros.append("unidades: estrutura circular")
            s.rollback()
            return rel
        for u in prontas:
            unidades[_texto(u.sigla)] = adicionar_unidade(
                s,
                ciclo,
                _texto(u.sigla),
                _texto(u.nome) or _texto(u.sigla),
                _texto(u.nivel) or "",
                _texto(u.sigla_superior),
            )
            restantes.remove(u)
    usuarios: dict[str, Usuario] = {}
    for g in ges.itertuples(index=False):
        u = obter_ou_criar_usuario(
            s, org, _texto(g.nome), _texto(g.email), _texto(g.perfil) or "gestor"
        )
        usuarios[(_texto(g.email) or "").lower()] = u
    for p in prog.itertuples(index=False):
        resp = [
            usuarios[e.strip().lower()]
            for e in str(_texto(p.respondentes_emails) or "").split(";")
            if e.strip()
        ]
        adicionar_programa(
            s,
            ciclo,
            _texto(p.codigo),
            _texto(p.nome) or "",
            unidades.get(_texto(p.unidade)),
            usuarios.get((_texto(p.gestor_efetivo_email) or "").lower()),
            resp,
            None if pd.isna(p.orcamento_oficial) else float(p.orcamento_oficial),
            None if pd.isna(p.ano_execucao) else int(p.ano_execucao),
            True if pd.isna(p.ativo) else str(p.ativo).strip().lower() in ("1", "true", "sim", "s"),
        )
    rel.unidades, rel.gestores, rel.programas = len(unidades), len(usuarios), len(prog)
    registrar(s, "importar_cadastro", "ciclo", ciclo.id, usuario_id, programas=rel.programas)
    return rel
