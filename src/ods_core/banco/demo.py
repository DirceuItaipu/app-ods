"""Carga da demonstração (§10): ciclo completo a partir de ``demo/respostas_demo_cognito.xlsx``.

Os dados de demonstração são respostas reais de 2024 anonimizadas (códigos, nomes,
gestores, siglas, orçamentos e datas fictícios). A estrutura é deduzida das siglas
``ÁREA-NN.DIR-X`` (área ``ÁREA-NN`` dentro da diretoria ``DIR-X``).
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ods_core.banco.agregacao import agregar_processamento
from ods_core.banco.auditoria import registrar
from ods_core.banco.cadastros import (
    adicionar_programa,
    adicionar_unidade,
    criar_ciclo,
    criar_organizacao,
    obter_ou_criar_usuario,
)
from ods_core.banco.modelos import Ciclo, Organizacao, Processamento, RefVersao
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.banco.resultados import importar_coleta, processar_ciclo
from ods_core.leitura import ler_export_cognito
from ods_core.referencia import base_padrao

_NOME = Path("demo") / "respostas_demo_cognito.xlsx"


def _arquivo_padrao() -> Path:
    """Pasta do app (Docker: /app) ou raiz do repositório (desenvolvimento)."""
    for base in (Path.cwd(), Path(__file__).resolve().parents[3]):
        if (base / _NOME).exists():
            return base / _NOME
    return Path.cwd() / _NOME


ARQUIVO_PADRAO = _arquivo_padrao()


def carregar_demo(
    s: Session, arquivo: str | Path = ARQUIVO_PADRAO, ano: int = 2024, usuario_id: int | None = None
) -> Processamento:
    org = s.scalar(select(Organizacao).order_by(Organizacao.id))
    if org is None:
        org = criar_organizacao(s, "Organização de Demonstração")
    if s.scalar(select(Ciclo).where(Ciclo.organizacao_id == org.id, Ciclo.ano == ano)):
        raise ValueError(f"já existe um ciclo {ano} nesta organização")
    coleta = ler_export_cognito(arquivo)
    versao = s.scalar(select(RefVersao).order_by(RefVersao.id.desc()))
    if versao is None:
        versao = importar_base_referencia(s, base_padrao(), usuario_id)
        importar_criterios_padrao(s, org, usuario_id)
    ciclo = criar_ciclo(s, org, ano, ref_versao_id=versao.id, usuario_id=usuario_id)
    ciclo.parametros = {**ciclo.parametros, "demonstracao": True}

    unidades = {}
    for area in sorted(coleta.respostas["area"].dropna().unique()):
        sigla_area, _, diretoria = area.partition(".")
        if diretoria and diretoria not in unidades:
            unidades[diretoria] = adicionar_unidade(
                s, ciclo, diretoria, f"Diretoria {diretoria[-1]}", "Diretoria"
            )
        unidades[area] = adicionar_unidade(
            s, ciclo, sigla_area, f"Área {sigla_area[-2:]}", "Área", diretoria or None
        )
    respondentes: dict[str, list] = {}
    dados: dict[str, tuple] = {}
    for _, r in coleta.respostas.sort_values("enviado_em").iterrows():
        codigo = r["programa_codigo"]
        if not (isinstance(codigo, str) and codigo.isdigit() and len(codigo) == 9):
            continue  # códigos inválidos ficam de fora do cadastro (viram pendência)
        respondentes.setdefault(codigo, [])
        g = str(r["gestor"])
        if g not in respondentes[codigo]:
            respondentes[codigo].append(g)
        dados[codigo] = (r["programa_nome"], r["area"], r["orcamento"])
    for codigo, (nome, area, orc) in dados.items():
        gestores = [obter_ou_criar_usuario(s, org, g) for g in respondentes[codigo]]
        # Um só respondente → gestor efetivo; vários → indefinido (exercita a pendência).
        efetivo = gestores[0] if len(gestores) == 1 else None
        adicionar_programa(
            s, ciclo, codigo, str(nome), unidades.get(area), efetivo, gestores, float(orc), ano
        )
    importar_coleta(s, ciclo, coleta, "cognito", usuario_id)
    proc, _ = processar_ciclo(s, ciclo, usuario_id=usuario_id)
    agregar_processamento(s, proc, usuario_id=usuario_id)
    registrar(s, "carregar_demo", "ciclo", ciclo.id, usuario_id, respostas=len(coleta.respostas))
    return proc
