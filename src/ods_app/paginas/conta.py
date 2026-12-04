import streamlit as st

from ods_app import estado
from ods_core.banco.acesso import ErroAcesso, autenticar, definir_senha


def pagina() -> None:
    with estado.sessao() as s:
        usuario = estado.usuario_logado(s)
        if usuario is None:
            st.stop()
        st.title("Minha conta")
        st.write(
            f"**{estado.md(usuario.nome)}** · {estado.md(usuario.email)} · perfil {usuario.perfil}"
        )
        email = usuario.email
    st.subheader("Trocar senha")
    with st.form("senha", clear_on_submit=True):
        atual = st.text_input("Senha atual", type="password")
        nova = st.text_input(
            "Nova senha (mín. 10 caracteres, com letras e números)", type="password"
        )
        repete = st.text_input("Repita a nova senha", type="password")
        ok = st.form_submit_button("Trocar senha")
    if not ok:
        return
    if nova != repete:
        st.error("As senhas novas não conferem.")
        return
    erro = None
    with estado.sessao() as s:
        try:
            u = autenticar(s, email, atual)
            definir_senha(s, u, nova, u.id)
        except ErroAcesso as e:
            erro = str(e)
    st.error(erro) if erro else st.success("Senha alterada.")
