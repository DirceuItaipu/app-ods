"""Modelo de dados (§8) — SQLAlchemy 2.0.

Tudo que muda de um ano para outro (estrutura, programas, gestores, critérios)
pertence a um ``Ciclo``. A base de referência ODS Brasil é versionada
(``RefVersao``) e cada ciclo aponta para a versão que usou.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PERFIS = ("administrador", "gerencia", "gestor", "leitor")
ESTADOS_CICLO = (
    "rascunho",
    "coleta_aberta",
    "coleta_fechada",
    "em_processamento",
    "em_revisao",
    "publicado",
    "arquivado",
)
ORIGENS_RESPOSTA = ("app", "excel", "cognito")
NIVEIS = ("Alta", "Média", "Baixa", "Não se Aplica")


def agora() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON}


# --- Organização e usuários --------------------------------------------------


class Organizacao(Base):
    __tablename__ = "organizacao"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    logotipo: Mapped[bytes | None] = mapped_column(LargeBinary)
    idioma: Mapped[str] = mapped_column(String(10), default="pt-BR")
    moeda: Mapped[str] = mapped_column(String(3), default="USD")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (UniqueConstraint("organizacao_id", "email"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organizacao_id: Mapped[int] = mapped_column(ForeignKey("organizacao.id"))
    nome: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(254))
    perfil: Mapped[str] = mapped_column(String(20), default="gestor")
    senha_hash: Mapped[str | None] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    tentativas_falhas: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


# --- Base de referência ODS Brasil (versionada) ------------------------------


class RefVersao(Base):
    __tablename__ = "ref_versao"
    id: Mapped[int] = mapped_column(primary_key=True)
    fonte: Mapped[str] = mapped_column(String(300))
    data_extracao: Mapped[date] = mapped_column(Date)
    descricao: Mapped[str | None] = mapped_column(Text)
    importado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    metas: Mapped[list[RefMeta]] = relationship(back_populates="versao", order_by="RefMeta.ordem")


class RefObjetivo(Base):
    __tablename__ = "ref_objetivo"
    versao_id: Mapped[int] = mapped_column(ForeignKey("ref_versao.id"), primary_key=True)
    ods: Mapped[int] = mapped_column(Integer, primary_key=True)
    nome_curto: Mapped[str] = mapped_column(String(120))
    descricao: Mapped[str] = mapped_column(Text)


class RefMeta(Base):
    __tablename__ = "ref_meta"
    versao_id: Mapped[int] = mapped_column(ForeignKey("ref_versao.id"), primary_key=True)
    #: Chave estável entre ciclos: código global (ou nacional, quando só há nacional).
    codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    ods: Mapped[int] = mapped_column(Integer)
    ordem: Mapped[int] = mapped_column(Integer)
    codigos_nacionais: Mapped[str | None] = mapped_column(String(60))
    tipo: Mapped[str] = mapped_column(String(20))
    igual_ao_global: Mapped[bool] = mapped_column(Boolean, default=False)
    texto_global: Mapped[str] = mapped_column(Text)
    texto_nacional: Mapped[str | None] = mapped_column(Text)
    #: Texto mostrado ao gestor (meta nacional; regras em docs/decisoes_metodologicas.md).
    texto_exibido: Mapped[str] = mapped_column(Text)
    nota: Mapped[str | None] = mapped_column(Text)
    versao: Mapped[RefVersao] = relationship(back_populates="metas")


class RefIndicador(Base):
    __tablename__ = "ref_indicador"
    versao_id: Mapped[int] = mapped_column(ForeignKey("ref_versao.id"), primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), primary_key=True)
    meta_codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))  # global | nacional
    nome: Mapped[str] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(String(60))


# --- Critérios por nível (texto de apoio ao gestor, §5.1) --------------------


class CriterioPadrao(Base):
    """Critérios da organização (ponto de partida de cada novo ciclo)."""

    __tablename__ = "criterio_padrao"
    organizacao_id: Mapped[int] = mapped_column(ForeignKey("organizacao.id"), primary_key=True)
    meta_codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    nivel: Mapped[str] = mapped_column(String(20), primary_key=True)
    texto: Mapped[str] = mapped_column(Text)


class CriterioNivel(Base):
    """Critérios congelados de um ciclo (versionados por ciclo)."""

    __tablename__ = "criterio_nivel"
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"), primary_key=True)
    meta_codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    nivel: Mapped[str] = mapped_column(String(20), primary_key=True)
    texto: Mapped[str] = mapped_column(Text)


# --- Ciclo e cadastros --------------------------------------------------------


class Ciclo(Base):
    __tablename__ = "ciclo"
    __table_args__ = (UniqueConstraint("organizacao_id", "ano"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organizacao_id: Mapped[int] = mapped_column(ForeignKey("organizacao.id"))
    ano: Mapped[int] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(20), default="rascunho")
    #: Parâmetros metodológicos do ciclo (``Parametros.como_dict()``).
    parametros: Mapped[dict] = mapped_column(JSON, default=dict)
    ref_versao_id: Mapped[int | None] = mapped_column(ForeignKey("ref_versao.id"))
    prazo_coleta: Mapped[date | None] = mapped_column(Date)
    #: Processamento cujos resultados foram publicados (visíveis a gerência, leitores e gestores).
    processamento_publicado_id: Mapped[int | None] = mapped_column(
        ForeignKey("processamento.id", use_alter=True, name="fk_ciclo_publicado")
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    unidades: Mapped[list[Unidade]] = relationship(back_populates="ciclo")
    programas: Mapped[list[Programa]] = relationship(back_populates="ciclo")


class Unidade(Base):
    """Nó da estrutura hierárquica livre (ex.: Diretoria → Superintendência → …)."""

    __tablename__ = "unidade"
    __table_args__ = (UniqueConstraint("ciclo_id", "sigla"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    pai_id: Mapped[int | None] = mapped_column(ForeignKey("unidade.id"))
    nivel: Mapped[str] = mapped_column(String(60))
    sigla: Mapped[str] = mapped_column(String(40))
    nome: Mapped[str] = mapped_column(String(200))
    ciclo: Mapped[Ciclo] = relationship(back_populates="unidades")
    pai: Mapped[Unidade | None] = relationship(remote_side=[id])


class Programa(Base):
    __tablename__ = "programa"
    __table_args__ = (UniqueConstraint("ciclo_id", "codigo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    codigo: Mapped[str] = mapped_column(String(40))
    nome: Mapped[str] = mapped_column(String(300))
    unidade_id: Mapped[int | None] = mapped_column(ForeignKey("unidade.id"))
    gestor_efetivo_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    orcamento_oficial: Mapped[float | None] = mapped_column(Numeric(18, 2))
    ano_execucao: Mapped[int | None] = mapped_column(Integer)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    ciclo: Mapped[Ciclo] = relationship(back_populates="programas")
    unidade: Mapped[Unidade | None] = relationship()
    gestor_efetivo: Mapped[Usuario | None] = relationship()
    respondentes: Mapped[list[Usuario]] = relationship(secondary="programa_gestor")


class ProgramaGestor(Base):
    """Respondentes do programa (o gestor efetivo também deve constar aqui)."""

    __tablename__ = "programa_gestor"
    programa_id: Mapped[int] = mapped_column(ForeignKey("programa.id"), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)


class LinkAcesso(Base):
    __tablename__ = "link_acesso"
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    valido_ate: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


# --- Coleta -------------------------------------------------------------------


class Resposta(Base):
    __tablename__ = "resposta"
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    programa_id: Mapped[int | None] = mapped_column(ForeignKey("programa.id"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    #: Como veio no arquivo (importações), antes da padronização.
    programa_texto: Mapped[str | None] = mapped_column(String(500))
    gestor_texto: Mapped[str | None] = mapped_column(String(200))
    orcamento_informado: Mapped[float | None] = mapped_column(Float)
    origem: Mapped[str] = mapped_column(String(10))
    id_externo: Mapped[str | None] = mapped_column(String(60))
    enviado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: rascunho | enviada | substituida (o histórico nunca é apagado)
    status: Mapped[str] = mapped_column(String(20), default="enviada")
    itens: Mapped[list[RespostaItem]] = relationship(cascade="all, delete-orphan")


class RespostaItem(Base):
    __tablename__ = "resposta_item"
    resposta_id: Mapped[int] = mapped_column(ForeignKey("resposta.id"), primary_key=True)
    meta_codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    valor: Mapped[str | None] = mapped_column(String(60))


# --- Processamento e resultados ----------------------------------------------


class Processamento(Base):
    """Uma execução do método sobre um ciclo (parâmetros e versões gravados — §7.3)."""

    __tablename__ = "processamento"
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    executado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    versao_app: Mapped[str] = mapped_column(String(20))
    ref_versao_id: Mapped[int | None] = mapped_column(ForeignKey("ref_versao.id"))
    parametros: Mapped[dict] = mapped_column(JSON)
    #: Situação de cada resposta após a limpeza (id → valida/pendente/descartada).
    situacao_respostas: Mapped[dict] = mapped_column(JSON, default=dict)


class Ocorrencia(Base):
    """Log da limpeza, pendências, alertas, exclusões e exceções de um processamento."""

    __tablename__ = "ocorrencia"
    id: Mapped[int] = mapped_column(primary_key=True)
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"))
    etapa: Mapped[str] = mapped_column(String(20))
    regra: Mapped[str] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(String(20))
    detalhe: Mapped[str] = mapped_column(Text)
    resposta_id: Mapped[int | None] = mapped_column(ForeignKey("resposta.id"))
    programa_codigo: Mapped[str | None] = mapped_column(String(40))
    #: aberta | resolvida | excecao (só para pendências)
    status: Mapped[str | None] = mapped_column(String(20))
    resolucao: Mapped[str | None] = mapped_column(Text)


class ProgramaProcessado(Base):
    __tablename__ = "programa_processado"
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"), primary_key=True)
    programa_codigo: Mapped[str] = mapped_column(String(40), primary_key=True)
    n_respondentes: Mapped[int] = mapped_column(Integer)
    decisao: Mapped[str] = mapped_column(String(40))
    resposta_id: Mapped[int | None] = mapped_column(ForeignKey("resposta.id"))
    menor_concordancia: Mapped[float | None] = mapped_column(Float)
    p_monte_carlo: Mapped[float | None] = mapped_column(Float)
    situacao: Mapped[str] = mapped_column(String(40))
    k: Mapped[int | None] = mapped_column(Integer)


class Concordancia(Base):
    __tablename__ = "concordancia"
    id: Mapped[int] = mapped_column(primary_key=True)
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"))
    programa_codigo: Mapped[str] = mapped_column(String(40))
    resposta_a: Mapped[int] = mapped_column(ForeignKey("resposta.id"))
    resposta_b: Mapped[int] = mapped_column(ForeignKey("resposta.id"))
    concordancia: Mapped[float] = mapped_column(Float)
    kappa_cohen: Mapped[float | None] = mapped_column(Float)
    kappa_ponderado: Mapped[float | None] = mapped_column(Float)
    gwet_ac1: Mapped[float | None] = mapped_column(Float)


class Significancia(Base):
    __tablename__ = "significancia"
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"), primary_key=True)
    resposta_id: Mapped[int] = mapped_column(ForeignKey("resposta.id"), primary_key=True)
    n_categorias: Mapped[int] = mapped_column(Integer)
    testavel: Mapped[bool] = mapped_column(Boolean)
    qui2: Mapped[float | None] = mapped_column(Float)
    gl: Mapped[int] = mapped_column(Integer)
    p_assintotico: Mapped[float | None] = mapped_column(Float)
    p_monte_carlo: Mapped[float | None] = mapped_column(Float)
    significativo: Mapped[bool] = mapped_column(Boolean)


class ResultadoPrograma(Base):
    __tablename__ = "resultado_programa"
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"), primary_key=True)
    programa_codigo: Mapped[str] = mapped_column(String(40), primary_key=True)
    ods: Mapped[int] = mapped_column(Integer, primary_key=True)
    grupo: Mapped[int | None] = mapped_column(Integer)
    categoria: Mapped[str] = mapped_column(String(20))
    rotulo_auto: Mapped[str] = mapped_column(String(20))
    regra: Mapped[str] = mapped_column(String(40))
    escore_medio: Mapped[float] = mapped_column(Float)
    escore_maximo: Mapped[float] = mapped_column(Float)
    alerta: Mapped[str | None] = mapped_column(Text)
    #: Revisão do administrador (§6.7): valor automático preservado ao lado.
    rotulo_final: Mapped[str | None] = mapped_column(String(20))
    justificativa: Mapped[str | None] = mapped_column(Text)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    revisado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResultadoUnidade(Base):
    """Rótulo agregado de uma unidade da hierarquia (ou da organização: ``unidade_id`` nulo).

    ``metodo``: ``rotulos_filhos`` (padrão, §6.8) ou ``respostas`` (alternativo).
    """

    __tablename__ = "resultado_unidade"
    __table_args__ = (UniqueConstraint("processamento_id", "unidade_id", "ods", "metodo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"))
    unidade_id: Mapped[int | None] = mapped_column(ForeignKey("unidade.id"))
    ods: Mapped[int] = mapped_column(Integer)
    metodo: Mapped[str] = mapped_column(String(30))
    n_filhos: Mapped[int] = mapped_column(Integer)
    grupo: Mapped[int | None] = mapped_column(Integer)
    categoria: Mapped[str] = mapped_column(String(20))
    rotulo_auto: Mapped[str] = mapped_column(String(20))
    regra: Mapped[str] = mapped_column(String(40))
    rotulo_final: Mapped[str | None] = mapped_column(String(20))
    justificativa: Mapped[str | None] = mapped_column(Text)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    revisado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Artefato(Base):
    """Tabelas, coordenadas, dendrogramas… de cada classificação (§6.6, item 9)."""

    __tablename__ = "artefato"
    id: Mapped[int] = mapped_column(primary_key=True)
    processamento_id: Mapped[int] = mapped_column(ForeignKey("processamento.id"))
    programa_codigo: Mapped[str | None] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(String(40))
    conteudo: Mapped[dict] = mapped_column(JSON)


# --- Auditoria ----------------------------------------------------------------


class Auditoria(Base):
    """Trilha imutável (§7.2): o banco recusa UPDATE e DELETE (gatilhos na migração)."""

    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    quando: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    usuario_id: Mapped[int | None] = mapped_column(Integer)
    acao: Mapped[str] = mapped_column(String(60))
    entidade: Mapped[str | None] = mapped_column(String(60))
    entidade_id: Mapped[str | None] = mapped_column(String(60))
    detalhe: Mapped[dict] = mapped_column(JSON, default=dict)


# --- Resoluções de pendências (§6.3, §6.4) -----------------------------------


class Resolucao(Base):
    """Decisão do administrador sobre uma pendência; vale para os próximos processamentos.

    tipo: ``correcao_codigo`` (chave = texto do programa no arquivo, valor = código),
    ``excecao_concordancia`` (chave = código, justificativa obrigatória) ou
    ``reabertura`` (chave = código: aguarda resposta conjunta dos gestores).
    """

    __tablename__ = "resolucao"
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    tipo: Mapped[str] = mapped_column(String(30))
    chave: Mapped[str] = mapped_column(String(500))
    valor: Mapped[str | None] = mapped_column(String(100))
    justificativa: Mapped[str | None] = mapped_column(Text)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)


# --- Resultado publicado na época (reprocessamento histórico, §6.10) ----------


class ResultadoHistorico(Base):
    """Rótulo como foi publicado originalmente (guardado ao lado do reprocessado)."""

    __tablename__ = "resultado_historico"
    __table_args__ = (UniqueConstraint("ciclo_id", "nivel", "entidade", "ods", "linha"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ciclo_id: Mapped[int] = mapped_column(ForeignKey("ciclo.id"))
    #: programa | unidade | diretoria
    nivel: Mapped[str] = mapped_column(String(20))
    #: Código do programa ou sigla da unidade/diretoria, como publicado.
    entidade: Mapped[str] = mapped_column(String(500))
    #: Programas publicados com mais de uma linha (um por gestor) recebem 1, 2…
    linha: Mapped[int] = mapped_column(Integer, default=1)
    ods: Mapped[int] = mapped_column(Integer)
    rotulo: Mapped[str] = mapped_column(String(20))
    fonte: Mapped[str] = mapped_column(String(200))
