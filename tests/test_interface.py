"""Testes da interface com o AppTest do Streamlit (sem navegador), em banco temporário."""

import secrets
from pathlib import Path

import pytest
from sqlalchemy import select
from streamlit.testing.v1 import AppTest

from ods_core.banco.acesso import definir_senha
from ods_core.banco.cadastros import criar_organizacao, obter_ou_criar_usuario
from ods_core.banco.modelos import Usuario
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

APP = str(Path(__file__).resolve().parents[1] / "src" / "ods_app" / "app.py")


@pytest.fixture
def banco(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'interface.db'}"
    monkeypatch.setenv("ODS_BANCO_URL", url)
    motor = criar_motor(url)
    migrar(motor)
    senha = "Teste" + secrets.token_hex(6) + "9"
    with fabrica_sessoes(motor)() as s:
        org = criar_organizacao(s, "Organização Fictícia")
        admin = obter_ou_criar_usuario(s, org, "Admin Teste", "admin@exemplo.org", "administrador")
        definir_senha(s, admin, senha)
        s.commit()
    AppTest.from_file(APP)  # garante import limpo
    import streamlit as st

    st.cache_resource.clear()
    return motor, senha


def _login(at: AppTest, email: str, senha: str) -> AppTest:
    at.text_input[0].input(email)
    at.text_input[1].input(senha)
    at.button[0].click()
    return at.run(timeout=30)


def test_tela_de_login(banco):
    at = AppTest.from_file(APP).run(timeout=30)
    assert not at.exception
    assert "Aderência" in at.title[0].value
    assert len(at.text_input) == 2


def test_senha_errada_e_recusada_e_registrada(banco):
    motor, _ = banco
    at = _login(AppTest.from_file(APP).run(timeout=30), "admin@exemplo.org", "errada-123456")
    assert not at.exception
    assert any("incorretos" in e.value for e in at.error)
    with fabrica_sessoes(motor)() as s:
        assert s.scalar(select(Usuario.tentativas_falhas)) == 1


def test_admin_entra_e_ve_o_menu(banco):
    _, senha = banco
    at = _login(AppTest.from_file(APP).run(timeout=30), "admin@exemplo.org", senha)
    assert not at.exception
    assert at.session_state["usuario_id"] is not None
    assert any(b.label == "Sair" for b in at.sidebar.button)


def _pagina_pendencias():
    """Executada pelo AppTest: abre a página de Pendências já logado."""
    from datetime import UTC, datetime

    import streamlit as st

    from ods_app.paginas import pendencias

    st.session_state.setdefault("usuario_id", 1)
    st.session_state["ultimo_uso"] = datetime.now(UTC)
    pendencias.pagina()


def test_pagina_de_pendencias_com_codigo_invalido(banco):
    """Pendência sem programa associado (código inválido) não pode quebrar a tela."""
    from conftest import montar_coleta, resposta_padrao

    from ods_core.banco.cadastros import criar_ciclo, obter_ou_criar_usuario
    from ods_core.banco.modelos import Organizacao
    from ods_core.banco.resultados import importar_coleta, processar_ciclo
    from ods_core.parametros import Parametros

    motor, _ = banco
    with fabrica_sessoes(motor)() as s:
        org = s.scalar(select(Organizacao))
        ciclo = criar_ciclo(s, org, 2025, Parametros(simulacoes_monte_carlo=200))
        obter_ou_criar_usuario(s, org, "Gestora", "g@exemplo.org")
        importar_coleta(
            s,
            ciclo,
            montar_coleta(
                [
                    {
                        "programa": "Programa sem código",
                        "gestor": "Gestora",
                        "itens": resposta_padrao(),
                    },
                    # dois respondentes que discordam → pendência COM programa associado
                    {
                        "programa": "000000001 : Com código",
                        "gestor": "Gestora",
                        "itens": resposta_padrao(),
                    },
                    {
                        "programa": "000000001 : Com código",
                        "gestor": "Outro",
                        "itens": resposta_padrao((1, 2, 3), (4, 5), (6,)),
                    },
                ]
            ),
        )
        processar_ciclo(s, ciclo)
        s.commit()
    at = AppTest.from_function(_pagina_pendencias).run(timeout=30)
    assert not at.exception, at.exception
    textos = " ".join(e.label for e in at.expander)
    assert "Programa sem código" in textos and "nan" not in textos.lower()
    assert "000000001" in textos  # a de concordância também aparece


def _pagina_questionario():
    """Executada pelo AppTest: abre o Questionário já logado (administrador)."""
    from datetime import UTC, datetime

    import streamlit as st

    from ods_app.paginas import questionario

    st.session_state.setdefault("usuario_id", 1)
    st.session_state["ultimo_uso"] = datetime.now(UTC)
    questionario.pagina()


def test_questionario_mantem_respostas_ao_trocar_de_programa(banco):
    """Erro 1 do roteiro 2025: ao trocar de programa e voltar, o rascunho sumia da tela."""
    from ods_core.banco.cadastros import adicionar_programa, criar_ciclo, mudar_estado
    from ods_core.banco.coleta import metas_do_ciclo, salvar_resposta
    from ods_core.banco.modelos import Organizacao
    from ods_core.banco.referencia import importar_base_referencia
    from ods_core.referencia import base_padrao

    motor, _ = banco
    with fabrica_sessoes(motor)() as s:
        org = s.scalar(select(Organizacao))
        versao = importar_base_referencia(s, base_padrao())
        ciclo = criar_ciclo(s, org, 2025, ref_versao_id=versao.id)
        admin = s.scalar(select(Usuario))
        p1 = adicionar_programa(s, ciclo, "000000001", "Programa Um", None, admin, [admin])
        adicionar_programa(s, ciclo, "000000002", "Programa Dois", None, admin, [admin])
        mudar_estado(s, ciclo, "coleta_aberta")
        metas = metas_do_ciclo(s, ciclo)
        salvar_resposta(s, ciclo, p1, admin, dict.fromkeys(metas[:10], "Alta"))
        s.commit()

    def respondidas(at):
        return next(p.text for p in at.get("progress") if "metas respondidas" in p.text)

    at = AppTest.from_function(_pagina_questionario).run(timeout=30)
    assert not at.exception, at.exception
    assert respondidas(at).startswith("10 de")
    seletor = at.selectbox[0]
    um, dois = seletor.options
    at = seletor.select(dois).run(timeout=30)
    assert respondidas(at).startswith("0 de")
    at.radio[0].set_value("Média")  # responde algo no programa 2
    at = at.run(timeout=30)
    at = at.selectbox[0].select(um).run(timeout=30)
    assert respondidas(at).startswith("10 de"), "rascunho do programa 1 sumiu"
    at = at.selectbox[0].select(dois).run(timeout=30)
    assert respondidas(at).startswith("1 de"), "resposta não salva do programa 2 sumiu"


def _pagina_ciclos():
    from datetime import UTC, datetime

    import streamlit as st

    from ods_app.paginas import ciclos

    st.session_state.setdefault("usuario_id", 1)
    st.session_state["ultimo_uso"] = datetime.now(UTC)
    ciclos.pagina()


def test_excluir_ciclo_pela_tela(banco, tmp_path, monkeypatch):
    """Melhoria M3: ano errado é recusado; ano certo apaga, com backup."""
    from ods_app.paginas import ciclos
    from ods_core.banco.cadastros import criar_ciclo
    from ods_core.banco.modelos import Ciclo, Organizacao

    monkeypatch.setattr(ciclos, "PASTA_BACKUP", str(tmp_path / "bk"))
    motor, _ = banco
    with fabrica_sessoes(motor)() as s:
        criar_ciclo(s, s.scalar(select(Organizacao)), 2026)
        s.commit()
    at = AppTest.from_function(_pagina_ciclos).run(timeout=30)
    assert not at.exception, at.exception
    campo = next(t for t in at.text_input if "digite o ano" in t.label)
    campo.input("2025")
    at = next(b for b in at.button if b.label == "Excluir definitivamente").click().run(timeout=30)
    assert any("digite o ano" in e.value for e in at.error)
    next(t for t in at.text_input if "digite o ano" in t.label).input("2026")
    at = next(b for b in at.button if b.label == "Excluir definitivamente").click().run(timeout=30)
    assert not at.exception, at.exception
    assert any("Ciclo 2026 excluído" in m.value for m in at.success)
    with fabrica_sessoes(motor)() as s:
        assert s.scalar(select(Ciclo)) is None
    assert len(list((tmp_path / "bk").glob("ods_*.db"))) == 1
