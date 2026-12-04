"""Coleta e resultados no banco: respostas, processamentos, artefatos e revisão (§6.7)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ods_core.banco.auditoria import registrar
from ods_core.banco.cadastros import cadastro_do_ciclo
from ods_core.banco.modelos import (
    Artefato,
    Ciclo,
    Concordancia,
    Ocorrencia,
    Processamento,
    Programa,
    ProgramaProcessado,
    Resposta,
    RespostaItem,
    ResultadoPrograma,
    Significancia,
    agora,
)
from ods_core.classificacao import NAO_ADERENTE
from ods_core.constantes import CATEGORIAS
from ods_core.leitura import Coleta
from ods_core.parametros import Parametros
from ods_core.pipeline import ResultadoFase1, processar

ROTULOS = (*CATEGORIAS[:3], NAO_ADERENTE)


def _num(v):
    """NaN/NumPy → tipos simples aceitos pelo banco."""
    if v is None:
        return None
    if isinstance(v, np.generic):
        v = v.item()
    return None if isinstance(v, float) and math.isnan(v) else v


# --- Coleta -------------------------------------------------------------------


def importar_coleta(
    s: Session, ciclo: Ciclo, coleta: Coleta, origem: str = "cognito", usuario_id=None
) -> list[Resposta]:
    """Grava as respostas de um arquivo (export Cognito ou modelo Excel) como vieram."""
    programas = {
        p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))
    }
    gravadas = []
    for rid, r in coleta.respostas.iterrows():
        resp = Resposta(
            ciclo_id=ciclo.id,
            programa_id=programas[r.programa_codigo].id if r.programa_codigo in programas else None,
            programa_texto=r.programa_bruto,
            gestor_texto=r.gestor,
            orcamento_informado=_num(r.orcamento),
            origem=origem,
            id_externo=str(rid),
            enviado_em=r.enviado_em.to_pydatetime() if not pd.isna(r.enviado_em) else None,
        )
        for meta, valor in coleta.itens.loc[rid].items():
            resp.itens.append(
                RespostaItem(meta_codigo=meta, valor=None if pd.isna(valor) else str(valor))
            )
        s.add(resp)
        gravadas.append(resp)
    s.flush()
    registrar(
        s, "importar_coleta", "ciclo", ciclo.id, usuario_id, origem=origem, respostas=len(gravadas)
    )
    return gravadas


def coleta_do_ciclo(s: Session, ciclo: Ciclo) -> Coleta:
    """Monta a ``Coleta`` (formato do núcleo) com as respostas enviadas do ciclo."""
    from ods_core.leitura import separar_programa
    from ods_core.metas import ordenar_metas

    respostas = list(
        s.scalars(
            select(Resposta).where(Resposta.ciclo_id == ciclo.id, Resposta.status == "enviada")
        )
    )
    programas = {p.id: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == ciclo.id))}
    linhas, itens = [], []
    for r in respostas:
        if r.programa_id in programas:
            codigo, nome = programas[r.programa_id].codigo, programas[r.programa_id].nome
        else:
            codigo, nome = separar_programa(r.programa_texto)
        linhas.append(
            {
                "area": None,
                "programa_codigo": codigo,
                "programa_nome": nome,
                "programa_bruto": r.programa_texto or f"{codigo} : {nome}",
                "orcamento": r.orcamento_informado,
                "gestor": r.gestor_texto,
                "enviado_em": r.enviado_em,
            }
        )
        itens.append({i.meta_codigo: i.valor for i in r.itens})
    ids = pd.Index([str(r.id) for r in respostas], name="resposta_id")
    resp_df = pd.DataFrame(linhas, index=ids)
    resp_df["orcamento"] = resp_df["orcamento"].astype(float)
    resp_df["enviado_em"] = pd.to_datetime(resp_df["enviado_em"], utc=True).dt.tz_localize(None)
    itens_df = pd.DataFrame(itens, index=ids).astype(object)
    return Coleta(respostas=resp_df, itens=itens_df[ordenar_metas(itens_df.columns)])


# --- Processamento ------------------------------------------------------------


def processar_ciclo(
    s: Session,
    ciclo: Ciclo,
    correcoes_programa: dict[str, str] | None = None,
    excecoes: dict[str, str] | None = None,
    usuario_id: int | None = None,
) -> tuple[Processamento, ResultadoFase1]:
    """Roda o método sobre as respostas do ciclo e grava tudo (§7.3: parâmetros e versões)."""
    from ods_core.banco.pendencias import ajustes_do_ciclo

    enviadas = s.scalar(
        select(func.count(Resposta.id)).where(
            Resposta.ciclo_id == ciclo.id, Resposta.status == "enviada"
        )
    )
    if not enviadas:
        raise ValueError("Nenhuma resposta enviada neste ciclo: não há o que processar.")
    campos = Parametros.__dataclass_fields__
    parametros = Parametros(**{k: v for k, v in ciclo.parametros.items() if k in campos})
    salvas_corr, salvas_exc = ajustes_do_ciclo(s, ciclo)
    correcoes_programa = {**salvas_corr, **(correcoes_programa or {})}
    excecoes = {**salvas_exc, **(excecoes or {})}
    resultado = processar(
        coleta_do_ciclo(s, ciclo),
        cadastro_do_ciclo(s, ciclo),
        parametros,
        correcoes_programa,
        excecoes,
    )
    proc = gravar_processamento(s, ciclo, resultado, usuario_id)
    return proc, resultado


def gravar_processamento(
    s: Session, ciclo: Ciclo, resultado: ResultadoFase1, usuario_id: int | None = None
) -> Processamento:
    resp = resultado.limpeza.respostas
    proc = Processamento(
        ciclo_id=ciclo.id,
        usuario_id=usuario_id,
        versao_app=resultado.registro["versao_app"],
        ref_versao_id=ciclo.ref_versao_id,
        parametros=resultado.registro["parametros"],
        situacao_respostas={str(k): v for k, v in resp["situacao"].items()},
    )
    s.add(proc)
    s.flush()
    rid = lambda x: None if x is None or pd.isna(x) else int(x)  # noqa: E731

    for o in resultado.ocorrencias.itertuples(index=False):
        s.add(
            Ocorrencia(
                processamento_id=proc.id,
                etapa=o.etapa,
                regra=o.regra,
                tipo=o.tipo,
                detalhe=o.detalhe,
                resposta_id=rid(o.resposta_id),
                programa_codigo=_num(o.programa),
                status="aberta" if o.tipo == "pendencia" else None,
            )
        )
    for p in resultado.concordancia.pares.itertuples(index=False):
        s.add(
            Concordancia(
                processamento_id=proc.id,
                programa_codigo=p.codigo,
                resposta_a=int(p.resposta_a),
                resposta_b=int(p.resposta_b),
                concordancia=float(p.concordancia),
                kappa_cohen=_num(p.kappa_cohen),
                kappa_ponderado=_num(p.kappa_ponderado),
                gwet_ac1=_num(p.gwet_ac1),
            )
        )
    for r, t in resultado.significancia.iterrows():
        s.add(
            Significancia(
                processamento_id=proc.id,
                resposta_id=int(r),
                n_categorias=int(t.n_categorias),
                testavel=bool(t.testavel),
                qui2=_num(t.qui2),
                gl=int(t.gl),
                p_assintotico=_num(t.p_assintotico),
                p_monte_carlo=_num(t.p_monte_carlo),
                significativo=bool(t.significativo),
            )
        )
    for codigo, p in resultado.programas.iterrows():
        cla = resultado.classificacoes.get(codigo)
        s.add(
            ProgramaProcessado(
                processamento_id=proc.id,
                programa_codigo=codigo,
                n_respondentes=int(p.n_respondentes),
                decisao=p.decisao,
                resposta_id=rid(p.resposta_escolhida),
                menor_concordancia=_num(p.menor_concordancia),
                p_monte_carlo=_num(p.p_monte_carlo),
                situacao=p.situacao,
                k=cla.k if cla else None,
            )
        )
    for linha in resultado.rotulos.itertuples(index=False):
        s.add(
            ResultadoPrograma(
                processamento_id=proc.id,
                programa_codigo=linha.codigo,
                ods=int(linha.ods),
                grupo=_num(linha.grupo),
                categoria=linha.categoria,
                rotulo_auto=linha.rotulo,
                regra=linha.regra,
                escore_medio=float(linha.escore_medio),
                escore_maximo=float(linha.escore_maximo),
                alerta=_num(linha.alerta),
            )
        )
    for codigo, c in resultado.classificacoes.items():
        s.add(
            Artefato(
                processamento_id=proc.id,
                programa_codigo=codigo,
                tipo="classificacao",
                conteudo=artefatos_classificacao(c),
            )
        )
    s.flush()
    registrar(
        s,
        "processar_ciclo",
        "processamento",
        proc.id,
        usuario_id,
        ciclo=ciclo.ano,
        programas=len(resultado.programas),
    )
    return proc


def artefatos_classificacao(c) -> dict:
    """Artefatos da §6.6, item 9, em JSON (os gráficos são desenhados a partir deles)."""

    def tabela(df: pd.DataFrame | None):
        if df is None:
            return None
        return {
            "indice": [str(i) for i in df.index],
            "colunas": [str(x) for x in df.columns],
            "valores": [[_num(v) for v in linha] for linha in df.to_numpy().tolist()],
        }

    return {
        "contagens": tabela(c.contagens),
        "residuos_ajustados": tabela(c.residuos),
        "autovalores": [float(x) for x in c.ca.autovalores],
        "percentual_inercia": [float(x) for x in c.ca.percentual_inercia],
        "coordenadas_linhas": tabela(c.ca.linhas),
        "coordenadas_colunas": tabela(c.ca.colunas),
        "k": c.k,
        "escolha_k": {
            str(k): (v if not isinstance(v, dict) else {str(a): _num(b) for a, b in v.items()})
            for k, v in c.escolha_k.items()
        },
        "dimensoes_clusterizacao": c.dimensoes_clusterizacao,
        "centros": tabela(c.centros),
        "grupo_das_categorias": None
        if c.grupo_das_categorias is None
        else {str(k): int(v) for k, v in c.grupo_das_categorias.items()},
        "dendrograma": None if c.arvore is None else c.arvore.matriz_ligacao(c.pesos).tolist(),
        "folhas": None
        if c.arvore is None
        else [str(c.ca.linhas.index[i]) for i in (c.arvore.ordem or range(c.arvore.n))],
    }


# --- Revisão final (§6.7) -----------------------------------------------------


def revisar_rotulo(
    s: Session,
    processamento_id: int,
    programa_codigo: str,
    ods: int,
    rotulo: str,
    justificativa: str,
    usuario_id: int,
) -> ResultadoPrograma:
    """Altera o rótulo de um ODS; o automático é preservado e a justificativa é obrigatória."""
    if rotulo not in ROTULOS:
        raise ValueError(f"rótulo inválido: {rotulo!r}")
    if not (justificativa or "").strip():
        raise ValueError("justificativa obrigatória")
    r = s.get(ResultadoPrograma, (processamento_id, programa_codigo, ods))
    if r is None:
        raise ValueError("resultado não encontrado")
    anterior = r.rotulo_final or r.rotulo_auto
    r.rotulo_final, r.justificativa = rotulo, justificativa.strip()
    r.revisado_por, r.revisado_em = usuario_id, agora()
    registrar(
        s,
        "revisar_rotulo",
        "resultado_programa",
        f"{processamento_id}/{programa_codigo}/{ods}",
        usuario_id,
        de=anterior,
        para=rotulo,
        justificativa=justificativa.strip(),
    )
    return r
