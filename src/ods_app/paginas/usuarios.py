"""Usuários e perfis (§3, §7.2)."""

import streamlit as st
from sqlalchemy import select

from ods_app import estado
from ods_core.banco.acesso import ErroAcesso, definir_senha
from ods_core.banco.auditoria import registrar
from ods_core.banco.cadastros import ErroCadastro, obter_ou_criar_usuario
from ods_core.banco.modelos import PERFIS, Usuario

DESCRICAO = {
    "administrador": "configura tudo, processa, revisa e publica",
    "gerencia": "acompanha resultados e andamento, sem editar",
    "gestor": "responde os próprios programas (normalmente pelo link individual)",
    "leitor": "vê apenas resultados publicados",
}


def pagina() -> None:
    st.title("Usuários")
    with estado.sessao() as s:
        eu = estado.exigir_pagina(s, "gerenciar_usuarios")
        org = estado.organizacao(s)
        if org is None:
            st.error(
                "Nenhuma organização cadastrada. Crie o administrador com "
                "`ods admin criar` e recarregue a página."
            )
            return
        lista = [
            {
                "id": u.id,
                "Nome": u.nome,
                "E-mail": u.email,
                "Perfil": u.perfil,
                "Ativo": u.ativo,
                "Tem senha": bool(u.senha_hash),
            }
            for u in s.scalars(
                select(Usuario).where(Usuario.organizacao_id == org.id).order_by(Usuario.nome)
            )
        ]
        eu_id = eu.id
    st.dataframe(
        [{k: v for k, v in u.items() if k != "id"} for u in lista],
        hide_index=True,
        use_container_width=True,
    )
    st.caption("Perfis: " + "; ".join(f"**{p}** — {d}" for p, d in DESCRICAO.items()))

    with st.expander("Novo usuário"):
        with st.form("novo_usuario", clear_on_submit=True):
            nome = st.text_input("Nome")
            email = st.text_input("E-mail")
            perfil = st.selectbox("Perfil", PERFIS, index=2)
            senha = st.text_input(
                "Senha inicial (só para administrador, gerência e leitor)", type="password"
            )
            criar = st.form_submit_button("Criar")
        if criar:
            erro = None
            with estado.sessao() as s:
                try:
                    if not nome.strip() or not email.strip():
                        raise ErroCadastro("Nome e e-mail são obrigatórios.")
                    u = obter_ou_criar_usuario(
                        s, estado.organizacao(s), nome, email.strip(), perfil
                    )
                    if senha:
                        definir_senha(s, u, senha, eu_id)
                    registrar(s, "criar_usuario", "usuario", u.id, eu_id, perfil=perfil)
                except (ErroCadastro, ErroAcesso) as e:
                    erro = str(e)
                    s.rollback()
            st.error(erro) if erro else st.rerun()

    with st.expander("Alterar usuário"):
        outros = [u for u in lista if u["id"] != eu_id]
        if not outros:
            st.caption("Nenhum outro usuário.")
            return
        uid = st.selectbox(
            "Usuário",
            [u["id"] for u in outros],
            format_func=lambda i: next(
                f"{u['Nome']} ({u['E-mail']})" for u in outros if u["id"] == i
            ),
        )
        atual = next(u for u in outros if u["id"] == uid)
        novo_perfil = st.selectbox("Perfil", PERFIS, index=PERFIS.index(atual["Perfil"]), key="pf")
        ativo = st.checkbox("Ativo", value=atual["Ativo"], key="at")
        nova_senha = st.text_input("Nova senha (opcional)", type="password", key="ns")
        if st.button("Salvar alterações"):
            erro = None
            with estado.sessao() as s:
                u = s.get(Usuario, uid)
                try:
                    if nova_senha:
                        definir_senha(s, u, nova_senha, eu_id)
                    registrar(
                        s,
                        "alterar_usuario",
                        "usuario",
                        u.id,
                        eu_id,
                        perfil_de=u.perfil,
                        perfil_para=novo_perfil,
                        ativo=ativo,
                    )
                    u.perfil, u.ativo = novo_perfil, ativo
                except ErroAcesso as e:
                    erro = str(e)
                    s.rollback()
            st.error(erro) if erro else st.success("Alterações salvas.")
