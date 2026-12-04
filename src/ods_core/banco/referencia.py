"""Base de referência ODS Brasil (§5) e critérios por nível (§5.1).

A base é importada de arquivo (CSV ou XLSX, gerados por
``scripts/extrair_ods_brasil.py``) — o app não depende de internet.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.auditoria import registrar
from ods_core.banco.modelos import (
    NIVEIS,
    CriterioNivel,
    CriterioPadrao,
    Organizacao,
    RefIndicador,
    RefMeta,
    RefObjetivo,
    RefVersao,
)

COLUNAS = {
    "objetivos": ["ods", "nome_curto", "descricao"],
    "metas": [
        "codigo",
        "ods",
        "ordem",
        "codigos_nacionais",
        "tipo",
        "igual_ao_global",
        "texto_global",
        "texto_nacional",
        "texto_exibido",
        "nota",
    ],
    "indicadores": ["codigo", "meta", "tipo", "nome", "status"],
    "versao": ["fonte", "data_extracao"],
}


class ErroReferencia(ValueError):
    pass


def _ler(origem: Path) -> dict[str, pd.DataFrame]:
    if origem.is_dir():
        return {
            n: pd.read_csv(origem / f"{n}.csv", dtype=object, keep_default_na=False)
            for n in COLUNAS
        }
    abas = pd.read_excel(origem, sheet_name=None, dtype=object, keep_default_na=False)
    return {n: abas[n] for n in COLUNAS if n in abas}


def _txt(v) -> str | None:
    return None if v is None or (isinstance(v, float) and v != v) or str(v) == "" else str(v)


def importar_base_referencia(
    s: Session, origem: str | Path, usuario_id: int | None = None
) -> RefVersao:
    """Importa uma versão da base. Valida a estrutura antes de gravar."""
    tabelas = _ler(Path(origem))
    erros = [f"tabela ausente: {n}" for n in COLUNAS if n not in tabelas]
    for n, cols in COLUNAS.items():
        if n in tabelas and (faltam := [c for c in cols if c not in tabelas[n].columns]):
            erros.append(f"{n}: colunas ausentes: {', '.join(faltam)}")
    if erros:
        raise ErroReferencia("; ".join(erros))
    metas = tabelas["metas"]
    if metas["codigo"].duplicated().any():
        raise ErroReferencia("metas: códigos repetidos")
    if not set(tabelas["indicadores"]["meta"]) <= set(metas["codigo"]):
        raise ErroReferencia("indicadores apontam para metas inexistentes")

    v = tabelas["versao"].iloc[0]
    versao = RefVersao(
        fonte=str(v["fonte"]), data_extracao=date.fromisoformat(str(v["data_extracao"]))
    )
    s.add(versao)
    s.flush()
    for o in tabelas["objetivos"].itertuples(index=False):
        s.add(
            RefObjetivo(
                versao_id=versao.id, ods=int(o.ods), nome_curto=o.nome_curto, descricao=o.descricao
            )
        )
    for m in metas.itertuples(index=False):
        s.add(
            RefMeta(
                versao_id=versao.id,
                codigo=m.codigo,
                ods=int(m.ods),
                ordem=int(m.ordem),
                codigos_nacionais=_txt(m.codigos_nacionais),
                tipo=m.tipo,
                igual_ao_global=str(m.igual_ao_global).strip().lower() in ("true", "1"),
                texto_global=m.texto_global,
                texto_nacional=_txt(m.texto_nacional),
                texto_exibido=m.texto_exibido,
                nota=_txt(m.nota),
            )
        )
    vistos = set()
    for i in tabelas["indicadores"].itertuples(index=False):
        if (i.codigo, i.meta) in vistos:
            continue
        vistos.add((i.codigo, i.meta))
        s.add(
            RefIndicador(
                versao_id=versao.id,
                codigo=i.codigo,
                meta_codigo=i.meta,
                tipo=i.tipo,
                nome=i.nome,
                status=_txt(i.status),
            )
        )
    s.flush()
    registrar(
        s,
        "importar_referencia",
        "ref_versao",
        versao.id,
        usuario_id,
        metas=len(metas),
        data_extracao=str(versao.data_extracao),
    )
    return versao


def metas_da_versao(s: Session, versao_id: int) -> list[RefMeta]:
    return list(
        s.scalars(select(RefMeta).where(RefMeta.versao_id == versao_id).order_by(RefMeta.ordem))
    )


# --- Critérios ----------------------------------------------------------------


def importar_criterios(
    s: Session,
    org: Organizacao,
    origem: str | Path | pd.DataFrame,
    ciclo_id: int | None = None,
    usuario_id: int | None = None,
) -> int:
    """Importa critérios (uma linha por meta; colunas ``meta`` e uma por nível).

    Sem ``ciclo_id`` grava os critérios padrão da organização; com ``ciclo_id``,
    os do ciclo. Textos existentes são substituídos.
    """
    df = (
        origem
        if isinstance(origem, pd.DataFrame)
        else (
            pd.read_csv(origem, dtype=object)
            if str(origem).endswith(".csv")
            else pd.read_excel(origem, dtype=object)
        )
    )
    faltam = [c for c in ("meta", *NIVEIS) if c not in df.columns]
    if faltam:
        raise ErroReferencia(f"critérios: colunas ausentes: {', '.join(faltam)}")
    n = 0
    modelo = CriterioNivel if ciclo_id else CriterioPadrao
    chave = {"ciclo_id": ciclo_id} if ciclo_id else {"organizacao_id": org.id}
    for linha in df.itertuples(index=False):
        for nivel, texto in zip(NIVEIS, linha[1:5], strict=True):
            texto = _txt(texto)
            if not texto:
                continue
            existente = s.get(modelo, {**chave, "meta_codigo": linha.meta, "nivel": nivel})
            if existente:
                existente.texto = texto
            else:
                s.add(modelo(**chave, meta_codigo=linha.meta, nivel=nivel, texto=texto))
            n += 1
    registrar(
        s,
        "importar_criterios",
        "ciclo" if ciclo_id else "organizacao",
        ciclo_id or org.id,
        usuario_id,
        textos=n,
    )
    return n


def importar_criterios_padrao(s: Session, org: Organizacao, usuario_id: int | None = None) -> int:
    """Carrega na organização os critérios padrão de fábrica distribuídos com o app."""
    from ods_core.referencia import criterios_padrao

    return importar_criterios(s, org, criterios_padrao(), usuario_id=usuario_id)
