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
