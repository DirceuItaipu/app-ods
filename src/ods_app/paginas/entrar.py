import streamlit as st

from ods_app import estado
from ods_core.banco.acesso import ErroAcesso, autenticar


def pagina() -> None:
    st.title("App de Aderência de Programas aos ODS")
    aviso = st.session_state.pop("aviso_login", None)
    if aviso:
        st.warning(aviso)
    st.write(
        "Gestores: use o link individual recebido por e-mail. "
        "Demais perfis: entre com e-mail e senha."
    )
    with st.form("login"):
        email = st.text_input("E-mail")
        senha = st.text_input("Senha", type="password")
        enviado = st.form_submit_button("Entrar", type="primary")
    if not enviado:
        return
    erro = None
    with estado.sessao() as s:
        # O erro é tratado DENTRO da sessão: a tentativa falha e o contador de
        # bloqueio precisam ser gravados (sair da sessão com exceção desfaria tudo).
        try:
            estado.entrar(autenticar(s, email, senha))
        except ErroAcesso as e:
            erro = str(e)
    if erro:
        st.error(erro)
    else:
        st.rerun()
