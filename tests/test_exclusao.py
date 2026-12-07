"""Exclusão de ciclo (melhoria M3): confirmação, justificativa, backup e limpeza completa."""

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import func, inspect, select

from ods_core.banco.acesso import ErroAcesso
from ods_core.banco.agregacao import agregar_processamento, publicar
from ods_core.banco.cadastros import (
    criar_ciclo,
    criar_organizacao,
    importar_cadastro_excel,
    mudar_estado,
    obter_ou_criar_usuario,
)
from ods_core.banco.coleta import importar_coleta_excel
from ods_core.banco.exclusao import ErroExclusao, excluir_ciclo, exige_justificativa
from ods_core.banco.modelos import Auditoria, Base, Ciclo, Organizacao
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.banco.resultados import processar_ciclo
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.referencia import base_padrao

PASTA = Path(__file__).resolve().parents[1] / "demo" / "teste_2025"


@pytest.fixture
def cenario(tmp_path):
    """Dois ciclos: 2025 completo e publicado (arquivos fictícios) e 2026 em rascunho."""
    motor = criar_motor(f"sqlite:///{tmp_path / 'app.db'}")
    migrar(motor)
    s = fabrica_sessoes(motor)()
    org = criar_organizacao(s, "Organização Fictícia")
    versao = importar_base_referencia(s, base_padrao())
    importar_criterios_padrao(s, org)
    admin = obter_ou_criar_usuario(s, org, "Admin Teste", "admin@exemplo.org", "administrador")
    c25 = criar_ciclo(s, org, 2025, ref_versao_id=versao.id)
    assert importar_cadastro_excel(s, c25, PASTA / "cadastro_2025.xlsx").ok
    mudar_estado(s, c25, "coleta_aberta")
    assert importar_coleta_excel(s, c25, PASTA / "respostas_2025.xlsx", admin).ok
    proc, _ = processar_ciclo(s, c25)
    agregar_processamento(s, proc)
    for passo in ("coleta_fechada", "em_processamento", "em_revisao"):
        mudar_estado(s, c25, passo)
    publicar(s, c25, proc, admin)
    c26 = criar_ciclo(s, org, 2026, ref_versao_id=versao.id)
    s.commit()
    yield s, c25, c26, admin, tmp_path
    s.close()


def _linhas_por_tabela(s) -> dict[str, int]:
    return {
        t: s.scalar(select(func.count()).select_from(Base.metadata.tables[t]))
        for t in inspect(s.get_bind()).get_table_names()
        if t in Base.metadata.tables
    }


def test_confirmacao_justificativa_e_permissao(cenario):
    s, c25, _, admin, tmp = cenario
    assert exige_justificativa(c25)
    with pytest.raises(ErroExclusao, match="digite o ano"):
        excluir_ciclo(s, c25, admin, "2024", "motivo", tmp / "bk")
    with pytest.raises(ErroExclusao, match="justificativa"):
        excluir_ciclo(s, c25, admin, "2025", "  ", tmp / "bk")
    leitor = obter_ou_criar_usuario(
        s, s.get(Organizacao, admin.organizacao_id), "Leitor", "leitor@exemplo.org", "leitor"
    )
    with pytest.raises(ErroAcesso):
        excluir_ciclo(s, c25, leitor, "2025", "motivo", tmp / "bk")
    assert s.get(Ciclo, c25.id) is not None
    assert not (tmp / "bk").exists()  # nada foi copiado nem apagado


def test_exclui_ciclo_publicado_com_backup(cenario):
    s, c25, c26, admin, tmp = cenario
    antes = _linhas_por_tabela(s)
    id25, id26 = c25.id, c26.id
    r = excluir_ciclo(s, c25, admin, 2025, "Ciclo de teste", tmp / "bk")
    s.commit()
    assert r["programas"] == 12 and r["respostas"] == 15 and r["processamentos"] == 1
    assert s.get(Ciclo, id25) is None and s.get(Ciclo, id26) is not None
    depois = _linhas_por_tabela(s)
    # tudo o que era do ciclo sumiu; ficam usuários, base de referência e o ciclo 2026
    for tabela, n in depois.items():
        if tabela in (
            "usuario",
            "organizacao",
            "criterio_padrao",
            "auditoria",
        ) or tabela.startswith("ref_"):
            continue
        if tabela in ("ciclo", "criterio_nivel"):
            assert n == antes[tabela] // 2, tabela  # sobrou só o 2026
        else:
            assert n == 0, f"{tabela}: {n} linha(s) restante(s)"
    assert depois["usuario"] == antes["usuario"]
    reg = s.scalar(select(Auditoria).where(Auditoria.acao == "excluir_ciclo"))
    assert reg.detalhe["ano"] == 2025 and reg.detalhe["justificativa"] == "Ciclo de teste"
    # o backup guarda o ciclo apagado
    with sqlite3.connect(r["backup"]) as b:
        assert b.execute("select count(*) from ciclo where ano = 2025").fetchone()[0] == 1


def test_rascunho_dispensa_justificativa(cenario):
    s, _, c26, admin, tmp = cenario
    assert not exige_justificativa(c26)
    excluir_ciclo(s, c26, admin, "2026", None, tmp / "bk")
    s.commit()
    assert s.scalar(select(func.count(Ciclo.id))) == 1
