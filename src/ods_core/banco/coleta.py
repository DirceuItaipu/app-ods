"""Coleta pelo app e pelo modelo Excel (§6.2).

* Questionário montado da base de referência e dos critérios do ciclo.
* Rascunho editável; envio substitui o envio anterior do mesmo gestor (histórico preservado).
* Só durante a coleta aberta e até o prazo; gestor só responde os próprios programas.
* Programa reaberto para resposta conjunta: o novo envio substitui os de todos os gestores.
* Modelo Excel gerado pelo app; arquivo fora do padrão é recusado com relatório de erros.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.acesso import ErroAcesso, exigir, gestor_do_programa
from ods_core.banco.auditoria import registrar
from ods_core.banco.modelos import (
    Ciclo,
    CriterioNivel,
    Programa,
    RefMeta,
    RefObjetivo,
    Resolucao,
    Resposta,
    RespostaItem,
    Usuario,
    agora,
)
from ods_core.constantes import CATEGORIAS, NAO_SE_APLICA, normalizar_categoria


class ErroColeta(ValueError):
    pass


# --- Questionário -------------------------------------------------------------


@dataclass
class MetaQuestionario:
    codigo: str
    texto: str
    nota: str | None
    criterios: dict[str, str]


@dataclass
class PaginaODS:
    ods: int
    nome: str
    descricao: str
    url: str
    metas: list[MetaQuestionario] = field(default_factory=list)


def questionario(s: Session, ciclo: Ciclo) -> list[PaginaODS]:
    """Uma página por ODS, com as metas na ordem da base e os critérios do ciclo."""
    if ciclo.ref_versao_id is None:
        raise ErroColeta("O ciclo não tem base de referência ODS Brasil associada.")
    objetivos = {
        o.ods: o
        for o in s.scalars(select(RefObjetivo).where(RefObjetivo.versao_id == ciclo.ref_versao_id))
    }
    criterios: dict[str, dict[str, str]] = {}
    for c in s.scalars(select(CriterioNivel).where(CriterioNivel.ciclo_id == ciclo.id)):
        criterios.setdefault(c.meta_codigo, {})[c.nivel] = c.texto
    paginas: dict[int, PaginaODS] = {}
    for m in s.scalars(
        select(RefMeta).where(RefMeta.versao_id == ciclo.ref_versao_id).order_by(RefMeta.ordem)
    ):
        o = objetivos[m.ods]
        pagina = paginas.setdefault(
            m.ods,
            PaginaODS(
                m.ods,
                o.nome_curto,
                o.descricao,
                f"https://odsbrasil.gov.br/objetivo/objetivo?n={m.ods}",
            ),
        )
        pagina.metas.append(
            MetaQuestionario(m.codigo, m.texto_exibido, m.nota, criterios.get(m.codigo, {}))
        )
    return [paginas[k] for k in sorted(paginas)]


def metas_do_ciclo(s: Session, ciclo: Ciclo) -> list[str]:
    return [m.codigo for p in questionario(s, ciclo) for m in p.metas]


# --- Regras de acesso à coleta ------------------------------------------------


def coleta_aberta(ciclo: Ciclo, hoje: date | None = None) -> bool:
    hoje = hoje or date.today()
    return ciclo.estado == "coleta_aberta" and (
        ciclo.prazo_coleta is None or hoje <= ciclo.prazo_coleta
    )


def programas_do_gestor(s: Session, ciclo: Ciclo, usuario: Usuario) -> list[Programa]:
    programas = s.scalars(
        select(Programa)
        .where(Programa.ciclo_id == ciclo.id, Programa.ativo.is_(True))
        .order_by(Programa.codigo)
    ).all()
    if usuario.perfil == "administrador":
        return list(programas)
    return [p for p in programas if gestor_do_programa(s, usuario, p)]


def _checar(s: Session, ciclo: Ciclo, programa: Programa, usuario: Usuario) -> None:
    exigir(usuario, "responder")
    if programa.ciclo_id != ciclo.id:
        raise ErroColeta("Programa de outro ciclo.")
    if usuario.perfil != "administrador" and not gestor_do_programa(s, usuario, programa):
        raise ErroAcesso("Você não é respondente deste programa.")
    if not coleta_aberta(ciclo):
        raise ErroColeta("A coleta deste ciclo não está aberta (ou o prazo terminou).")


# --- Rascunho e envio ---------------------------------------------------------


def resposta_atual(
    s: Session, ciclo: Ciclo, programa: Programa, usuario: Usuario
) -> Resposta | None:
    """Rascunho, se houver; senão o último envio do gestor para o programa."""
    respostas = s.scalars(
        select(Resposta)
        .where(
            Resposta.ciclo_id == ciclo.id,
            Resposta.programa_id == programa.id,
            Resposta.usuario_id == usuario.id,
            Resposta.status.in_(("rascunho", "enviada")),
        )
        .order_by(Resposta.id.desc())
    ).all()
    rascunho = next((r for r in respostas if r.status == "rascunho"), None)
    return rascunho or (respostas[0] if respostas else None)


def todas_nao_se_aplica(respostas: dict[str, str]) -> bool:
    return bool(respostas) and all(v == NAO_SE_APLICA for v in respostas.values())


def salvar_resposta(
    s: Session,
    ciclo: Ciclo,
    programa: Programa,
    usuario: Usuario,
    respostas: dict[str, str | None],
    enviar: bool = False,
    orcamento_informado: float | None = None,
) -> Resposta:
    """Salva o rascunho; com ``enviar=True`` exige todas as metas e registra o envio.

    A confirmação de envio 100% "Não se Aplica" é feita pela interface antes de chamar.
    """
    _checar(s, ciclo, programa, usuario)
    validas = set(metas_do_ciclo(s, ciclo))
    normalizadas: dict[str, str | None] = {}
    for meta, valor in respostas.items():
        if meta not in validas:
            raise ErroColeta(f"Meta desconhecida: {meta}")
        if valor is not None and normalizar_categoria(valor) is None:
            raise ErroColeta(f"Resposta inválida na meta {meta}: {valor!r}")
        normalizadas[meta] = normalizar_categoria(valor) if valor is not None else None
    if enviar:
        faltando = [m for m in metas_do_ciclo(s, ciclo) if not normalizadas.get(m)]
        if faltando:
            raise ErroColeta(
                f"Faltam {len(faltando)} meta(s) sem resposta: "
                + ", ".join(faltando[:8])
                + ("…" if len(faltando) > 8 else "")
            )

    rascunho = s.scalar(
        select(Resposta).where(
            Resposta.ciclo_id == ciclo.id,
            Resposta.programa_id == programa.id,
            Resposta.usuario_id == usuario.id,
            Resposta.status == "rascunho",
        )
    )
    if rascunho is None:
        rascunho = Resposta(
            ciclo_id=ciclo.id,
            programa_id=programa.id,
            usuario_id=usuario.id,
            programa_texto=f"{programa.codigo} : {programa.nome}",
            gestor_texto=usuario.nome,
            origem="app",
            status="rascunho",
        )
        s.add(rascunho)
    rascunho.orcamento_informado = orcamento_informado
    rascunho.itens = [RespostaItem(meta_codigo=m, valor=v) for m, v in normalizadas.items() if v]
    if enviar:
        _substituir_anteriores(s, ciclo, programa, usuario)
        rascunho.status = "enviada"
        rascunho.enviado_em = agora()
    s.flush()
    registrar(
        s,
        "enviar_resposta" if enviar else "salvar_rascunho",
        "resposta",
        rascunho.id,
        usuario.id,
        programa=programa.codigo,
    )
    return rascunho


def _reabertura_ativa(s: Session, ciclo: Ciclo, programa: Programa) -> Resolucao | None:
    return s.scalar(
        select(Resolucao).where(
            Resolucao.ciclo_id == ciclo.id,
            Resolucao.tipo == "reabertura",
            Resolucao.chave == programa.codigo,
            Resolucao.ativo.is_(True),
        )
    )


def _substituir_anteriores(s: Session, ciclo: Ciclo, programa: Programa, usuario: Usuario) -> None:
    reaberto = _reabertura_ativa(s, ciclo, programa)
    filtro = [
        Resposta.ciclo_id == ciclo.id,
        Resposta.programa_id == programa.id,
        Resposta.status == "enviada",
    ]
    if not reaberto:  # envio normal: substitui só o do próprio gestor
        filtro.append(Resposta.usuario_id == usuario.id)
    for anterior in s.scalars(select(Resposta).where(*filtro)):
        anterior.status = "substituida"
    if reaberto:  # resposta conjunta substitui as de todos (§6.4)
        reaberto.ativo = False
        registrar(
            s, "resposta_conjunta", "programa", programa.id, usuario.id, programa=programa.codigo
        )


# --- Andamento ----------------------------------------------------------------


def andamento(s: Session, ciclo: Ciclo) -> pd.DataFrame:
    """Situação de cada (programa, respondente): não iniciado, rascunho ou enviado."""
    linhas = []
    for p in s.scalars(
        select(Programa)
        .where(Programa.ciclo_id == ciclo.id, Programa.ativo.is_(True))
        .order_by(Programa.codigo)
    ):
        for u in p.respondentes:
            r = resposta_atual(s, ciclo, p, u)
            situacao = (
                "não iniciado" if r is None else "rascunho" if r.status == "rascunho" else "enviado"
            )
            linhas.append(
                {
                    "programa": p.codigo,
                    "nome": p.nome,
                    "gestor": u.nome,
                    "efetivo": p.gestor_efetivo_id == u.id,
                    "situacao": situacao,
                    "enviado_em": r.enviado_em if r and r.status == "enviada" else None,
                    "reaberto": _reabertura_ativa(s, ciclo, p) is not None,
                }
            )
    return pd.DataFrame(
        linhas,
        columns=["programa", "nome", "gestor", "efetivo", "situacao", "enviado_em", "reaberto"],
    )


# --- Modelo Excel -------------------------------------------------------------

COLUNAS_FIXAS = ["programa_codigo", "gestor_email", "orcamento_executado"]


def gerar_modelo_coleta(s: Session, ciclo: Ciclo, caminho: str | Path) -> None:
    """Planilha com uma linha por (programa, respondente) e uma coluna por meta."""
    paginas = questionario(s, ciclo)
    metas = [m for p in paginas for m in p.metas]
    wb = Workbook()
    ws = wb.active
    ws.title = "respostas"
    ws.append(COLUNAS_FIXAS + [m.codigo for m in metas])
    for cel in ws[1]:
        cel.font = Font(bold=True)
        cel.fill = PatternFill("solid", fgColor="DDEBF7")
    for p in programas_do_gestor(s, ciclo, Usuario(perfil="administrador", ativo=True)):
        for u in p.respondentes:
            ws.append([p.codigo, u.email, None])
    ultima = max(ws.max_row, 500)
    dv = DataValidation(type="list", formula1='"' + ",".join(CATEGORIAS) + '"', allow_blank=True)
    dv.error = "Use Alta, Média, Baixa ou Não se Aplica"
    ws.add_data_validation(dv)
    inicio = len(COLUNAS_FIXAS) + 1
    from openpyxl.utils import get_column_letter

    dv.add(f"{get_column_letter(inicio)}2:{get_column_letter(inicio + len(metas) - 1)}{ultima}")
    ws.freeze_panes = ws.cell(row=2, column=inicio)
    ref = wb.create_sheet("metas")
    ref.append(["meta", "ods", "texto"])
    for p in paginas:
        for m in p.metas:
            ref.append([m.codigo, p.ods, m.texto + (f" ({m.nota})" if m.nota else "")])
    ref.column_dimensions["C"].width = 120
    inst = wb.create_sheet("instrucoes")
    for linha in [
        f"Modelo de coleta — ciclo {ciclo.ano}. Não altere os cabeçalhos nem os nomes das abas.",
        "Preencha uma linha por programa e gestor respondente (já listados).",
        "Respostas permitidas: Alta, Média, Baixa, Não se Aplica (todas obrigatórias).",
        "Os textos das metas estão na aba 'metas'. Arquivos fora do padrão são recusados.",
    ]:
        inst.append([linha])
    inst.column_dimensions["A"].width = 110
    for c in inst["A"]:
        c.alignment = Alignment(wrap_text=True)
    wb.save(caminho)


@dataclass
class RelatorioColeta:
    erros: list[str] = field(default_factory=list)
    respostas: int = 0

    @property
    def ok(self) -> bool:
        return not self.erros


def importar_coleta_excel(
    s: Session, ciclo: Ciclo, caminho: str | Path, usuario: Usuario
) -> RelatorioColeta:
    """Importa respostas do modelo. Qualquer erro → nada é gravado."""
    exigir(usuario, "importar")
    rel = RelatorioColeta()
    try:
        wb = load_workbook(caminho, read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 - arquivo ilegível
        rel.erros.append(f"Arquivo ilegível: {e}")
        return rel
    if "respostas" not in wb.sheetnames:
        rel.erros.append("Aba 'respostas' ausente (use o modelo gerado pelo app).")
        return rel
    linhas = list(wb["respostas"].iter_rows(values_only=True))
    if not linhas:
        rel.erros.append("Aba 'respostas' vazia.")
        return rel
    cab = [str(c).strip() if c is not None else "" for c in linhas[0]]
    metas = metas_do_ciclo(s, ciclo)
    if cab[: len(COLUNAS_FIXAS)] != COLUNAS_FIXAS:
        rel.erros.append(f"As primeiras colunas devem ser: {', '.join(COLUNAS_FIXAS)}.")
    if cab[len(COLUNAS_FIXAS) :] != metas:
        faltam = [m for m in metas if m not in cab]
        sobram = [c for c in cab[len(COLUNAS_FIXAS) :] if c not in metas]
        rel.erros.append(
            "Colunas de metas diferentes do modelo do ciclo"
            + (f"; faltam: {', '.join(faltam[:10])}" if faltam else "")
            + (f"; desconhecidas: {', '.join(sobram[:10])}" if sobram else "")
        )
    if rel.erros:
        return rel

    programas = {
        p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
    }
    validas = []
    for n, linha in enumerate(linhas[1:], start=2):
        if all(v in (None, "") for v in linha):
            continue
        codigo = str(linha[0]).strip() if linha[0] is not None else ""
        email = str(linha[1]).strip().lower() if linha[1] is not None else ""
        p = programas.get(codigo)
        if p is None:
            rel.erros.append(f"Linha {n}: programa {codigo!r} não cadastrado no ciclo.")
            continue
        u = next((x for x in p.respondentes if (x.email or "").lower() == email), None)
        if u is None:
            rel.erros.append(f"Linha {n}: {email!r} não é respondente do programa {codigo}.")
            continue
        valores = dict(zip(metas, linha[len(COLUNAS_FIXAS) :], strict=False))
        ruins = [m for m, v in valores.items() if normalizar_categoria(v) is None]
        if ruins:
            rel.erros.append(
                f"Linha {n}: resposta vazia ou inválida em {len(ruins)} meta(s): "
                + ", ".join(ruins[:6])
                + ("…" if len(ruins) > 6 else "")
            )
            continue
        try:
            orc = None if linha[2] in (None, "") else float(linha[2])
        except (TypeError, ValueError):
            rel.erros.append(f"Linha {n}: orçamento inválido {linha[2]!r}.")
            continue
        validas.append((p, u, {m: normalizar_categoria(v) for m, v in valores.items()}, orc))
    if rel.erros:
        return rel
    for p, u, valores, orc in validas:
        for anterior in s.scalars(
            select(Resposta).where(
                Resposta.ciclo_id == ciclo.id,
                Resposta.programa_id == p.id,
                Resposta.usuario_id == u.id,
                Resposta.status.in_(("enviada", "rascunho")),
            )
        ):
            anterior.status = "substituida"
        r = Resposta(
            ciclo_id=ciclo.id,
            programa_id=p.id,
            usuario_id=u.id,
            programa_texto=f"{p.codigo} : {p.nome}",
            gestor_texto=u.nome,
            orcamento_informado=orc,
            origem="excel",
            status="enviada",
            enviado_em=agora(),
        )
        r.itens = [RespostaItem(meta_codigo=m, valor=v) for m, v in valores.items()]
        s.add(r)
    s.flush()
    rel.respostas = len(validas)
    registrar(s, "importar_coleta_excel", "ciclo", ciclo.id, usuario.id, respostas=rel.respostas)
    return rel
