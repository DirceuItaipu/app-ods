"""Acesso (senhas, bloqueio, permissões, links), coleta e pendências — dados fictícios."""

import secrets
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from ods_core.banco.acesso import (
    TENTATIVAS_MAXIMAS,
    ErroAcesso,
    autenticar,
    definir_senha,
    entrar_por_link,
    exigir,
    gerar_link,
    gerar_links_do_ciclo,
    pode,
    problemas_da_senha,
    revogar_links,
)
from ods_core.banco.cadastros import (
    adicionar_programa,
    criar_ciclo,
    criar_organizacao,
    mudar_estado,
    obter_ou_criar_usuario,
)
from ods_core.banco.coleta import (
    ErroColeta,
    andamento,
    gerar_modelo_coleta,
    importar_coleta_excel,
    metas_do_ciclo,
    programas_do_gestor,
    questionario,
    salvar_resposta,
    todas_nao_se_aplica,
)
from ods_core.banco.modelos import Auditoria, LinkAcesso, Resposta
from ods_core.banco.pendencias import (
    aceitar_excecao,
    ajustes_do_ciclo,
    avisos_do_gestor,
    corrigir_codigo,
    listar_pendencias,
    reabrir_para_resposta_conjunta,
)
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.banco.resultados import processar_ciclo
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.constantes import ALTA, BAIXA, MEDIA, NAO_SE_APLICA
from ods_core.parametros import Parametros
from ods_core.referencia import base_padrao


def senha_teste() -> str:
    """Senha fictícia gerada na hora (nunca uma senha real)."""
    return "Teste" + secrets.token_hex(6) + "9"


@pytest.fixture
def s(tmp_path):
    m = criar_motor(f"sqlite:///{tmp_path / 'app.db'}")
    migrar(m)
    with fabrica_sessoes(m)() as sessao:
        yield sessao


@pytest.fixture
def cenario(s):
    """Organização, base e critérios de fábrica, ciclo com coleta aberta e 2 programas."""
    org = criar_organizacao(s, "Organização Fictícia")
    versao = importar_base_referencia(s, base_padrao())
    importar_criterios_padrao(s, org)
    ciclo = criar_ciclo(
        s,
        org,
        2025,
        Parametros(simulacoes_monte_carlo=300),
        versao.id,
        date.today() + timedelta(days=30),
    )
    admin = obter_ou_criar_usuario(s, org, "Admin Teste", "admin@exemplo.org", "administrador")
    ana = obter_ou_criar_usuario(s, org, "Ana Teste", "ana@exemplo.org")
    beto = obter_ou_criar_usuario(s, org, "Beto Teste", "beto@exemplo.org")
    leitor = obter_ou_criar_usuario(s, org, "Leo Leitor", "leo@exemplo.org", "leitor")
    p1 = adicionar_programa(s, ciclo, "000000001", "Programa Um", None, ana, [])
    p2 = adicionar_programa(s, ciclo, "000000002", "Programa Dois", None, ana, [beto])
    mudar_estado(s, ciclo, "coleta_aberta")
    return {
        "org": org,
        "ciclo": ciclo,
        "admin": admin,
        "ana": ana,
        "beto": beto,
        "leitor": leitor,
        "p1": p1,
        "p2": p2,
    }


def respostas_padrao(s, ciclo, alta=(7,), media=(9,), baixa=(12, 13)):
    r = {}
    for m in metas_do_ciclo(s, ciclo):
        ods = int(m.split(".")[0])
        r[m] = (
            ALTA
            if ods in alta
            else MEDIA
            if ods in media
            else BAIXA
            if ods in baixa
            else NAO_SE_APLICA
        )
    return r


# --- Senhas, login e bloqueio --------------------------------------------------


def test_politica_de_senha(cenario):
    ana = cenario["ana"]
    assert problemas_da_senha("curta1", ana)
    assert problemas_da_senha("semnumerosaqui", ana)
    assert problemas_da_senha("1234567890123", ana)
    assert problemas_da_senha("ana", ana)
    assert problemas_da_senha(senha_teste(), ana) == []


def test_login_e_bloqueio(s, cenario):
    ana = cenario["ana"]
    senha = senha_teste()
    definir_senha(s, ana, senha)
    assert ana.senha_hash.startswith("$argon2id$") and senha not in ana.senha_hash
    assert autenticar(s, "ANA@exemplo.org", senha) is ana
    for _ in range(TENTATIVAS_MAXIMAS):
        with pytest.raises(ErroAcesso, match="incorretos"):
            autenticar(s, "ana@exemplo.org", "errada")
    with pytest.raises(ErroAcesso, match="bloqueado"):
        autenticar(s, "ana@exemplo.org", senha)  # mesmo com a senha certa
    with pytest.raises(ErroAcesso, match="incorretos"):
        autenticar(s, "naoexiste@exemplo.org", senha)
    acoes = s.scalars(select(Auditoria.acao)).all()
    assert "login" in acoes and "login_falha" in acoes and "login_bloqueado" in acoes
    assert not any(senha in str(a.detalhe) for a in s.scalars(select(Auditoria)))


def test_permissoes_por_perfil(cenario):
    admin, ana, leitor = cenario["admin"], cenario["ana"], cenario["leitor"]
    assert pode(admin, "processar") and pode(admin, "responder")
    assert pode(ana, "responder") and not pode(ana, "processar")
    assert pode(leitor, "ver_resultados") and not pode(leitor, "ver_andamento")
    assert pode(ana, "ver_resultados")  # o gestor vê só os próprios resultados (filtro na tela)
    with pytest.raises(ErroAcesso):
        exigir(leitor, "responder")
    ana.ativo = False
    assert not pode(ana, "responder")


# --- Links -----------------------------------------------------------------------


def test_link_individual(s, cenario):
    ciclo, ana = cenario["ciclo"], cenario["ana"]
    token = gerar_link(s, ciclo, ana)
    link = s.scalar(select(LinkAcesso))
    assert token not in link.token_hash and len(token) >= 40
    usuario, c = entrar_por_link(s, token)
    assert usuario is ana and c is ciclo
    novo = gerar_link(s, ciclo, ana)  # revoga o anterior
    with pytest.raises(ErroAcesso):
        entrar_por_link(s, token)
    assert entrar_por_link(s, novo)[0] is ana
    revogar_links(s, ciclo, ana)
    with pytest.raises(ErroAcesso):
        entrar_por_link(s, novo)
    with pytest.raises(ErroAcesso):
        entrar_por_link(s, "inventado")


def test_link_expira_no_prazo(s, cenario):
    ciclo, ana = cenario["ciclo"], cenario["ana"]
    ciclo.prazo_coleta = date.today() - timedelta(days=1)
    token = gerar_link(s, ciclo, ana)
    with pytest.raises(ErroAcesso):
        entrar_por_link(s, token)


def test_lista_de_links_para_envio(s, cenario):
    df = gerar_links_do_ciclo(s, cenario["ciclo"], "https://ods.exemplo.org")
    assert list(df["email"]) == ["ana@exemplo.org", "beto@exemplo.org"]
    assert df.loc[0, "programas"].count("Programa") == 2
    assert df.loc[0, "link"].startswith("https://ods.exemplo.org/?acesso=")


# --- Questionário e coleta --------------------------------------------------------


def test_questionario(s, cenario):
    paginas = questionario(s, cenario["ciclo"])
    assert [p.ods for p in paginas] == list(range(1, 19))
    assert sum(len(p.metas) for p in paginas) == 179
    m = paginas[0].metas[0]
    assert m.codigo == "1.1" and set(m.criterios) == {ALTA, MEDIA, BAIXA, NAO_SE_APLICA}
    assert paginas[17].url.endswith("n=18")


def test_gestor_so_ve_e_responde_os_proprios_programas(s, cenario):
    ciclo, beto, p1, p2 = cenario["ciclo"], cenario["beto"], cenario["p1"], cenario["p2"]
    assert [p.codigo for p in programas_do_gestor(s, ciclo, beto)] == ["000000002"]
    with pytest.raises(ErroAcesso):
        salvar_resposta(s, ciclo, p1, beto, {})
    with pytest.raises(ErroAcesso):
        salvar_resposta(s, ciclo, p2, cenario["leitor"], {})


def test_rascunho_envio_e_substituicao(s, cenario):
    ciclo, ana, p1 = cenario["ciclo"], cenario["ana"], cenario["p1"]
    parcial = {"1.1": "alta", "1.2": None}
    r = salvar_resposta(s, ciclo, p1, ana, parcial)
    assert r.status == "rascunho" and {i.meta_codigo: i.valor for i in r.itens} == {"1.1": ALTA}
    with pytest.raises(ErroColeta, match="Faltam"):
        salvar_resposta(s, ciclo, p1, ana, parcial, enviar=True)
    with pytest.raises(ErroColeta, match="inválida"):
        salvar_resposta(s, ciclo, p1, ana, {"1.1": "talvez"})
    completa = respostas_padrao(s, ciclo)
    e1 = salvar_resposta(s, ciclo, p1, ana, completa, enviar=True)
    assert e1.id == r.id and e1.status == "enviada"
    e2 = salvar_resposta(s, ciclo, p1, ana, completa, enviar=True)
    assert e2.id != e1.id and e1.status == "substituida"  # histórico preservado
    assert s.scalar(select(Resposta).where(Resposta.id == e1.id)) is not None
    assert todas_nao_se_aplica({m: NAO_SE_APLICA for m in completa})
    tabela = andamento(s, ciclo)
    assert (
        tabela.set_index(["programa", "gestor"]).loc[("000000001", "Ana Teste"), "situacao"]
        == "enviado"
    )
    assert set(tabela["situacao"]) == {"enviado", "não iniciado"}


def test_coleta_fechada_ou_prazo_vencido(s, cenario):
    ciclo, ana, p1 = cenario["ciclo"], cenario["ana"], cenario["p1"]
    ciclo.prazo_coleta = date.today() - timedelta(days=1)
    with pytest.raises(ErroColeta, match="não está aberta"):
        salvar_resposta(s, ciclo, p1, ana, {})
    ciclo.prazo_coleta = None
    mudar_estado(s, ciclo, "coleta_fechada")
    with pytest.raises(ErroColeta):
        salvar_resposta(s, ciclo, p1, ana, {})


# --- Excel de coleta ---------------------------------------------------------------


def test_modelo_excel_ida_e_volta(s, cenario, tmp_path):
    ciclo, admin = cenario["ciclo"], cenario["admin"]
    arquivo = tmp_path / "coleta.xlsx"
    gerar_modelo_coleta(s, ciclo, arquivo)
    wb = load_workbook(arquivo)
    ws = wb["respostas"]
    assert ws.max_row == 4  # cabeçalho + (P1, Ana) + (P2, Ana) + (P2, Beto)
    metas = metas_do_ciclo(s, ciclo)
    resp = respostas_padrao(s, ciclo)
    for linha in range(2, 5):
        for j, m in enumerate(metas, start=4):
            ws.cell(row=linha, column=j, value=resp[m])
    wb.save(arquivo)
    rel = importar_coleta_excel(s, ciclo, arquivo, admin)
    assert rel.ok, rel.erros
    assert rel.respostas == 3
    assert s.scalar(select(Resposta).where(Resposta.origem == "excel")).status == "enviada"


def test_excel_invalido_recusado_sem_gravar(s, cenario, tmp_path):
    ciclo, admin = cenario["ciclo"], cenario["admin"]
    arquivo = tmp_path / "coleta.xlsx"
    gerar_modelo_coleta(s, ciclo, arquivo)
    wb = load_workbook(arquivo)
    ws = wb["respostas"]
    ws.cell(row=2, column=1, value="999999999")  # programa inexistente
    ws.cell(row=3, column=4, value="Talvez")  # valor fora do domínio (e demais vazios)
    wb.save(arquivo)
    rel = importar_coleta_excel(s, ciclo, arquivo, admin)
    assert not rel.ok
    texto = " ".join(rel.erros)
    assert "não cadastrado" in texto and "inválida" in texto
    assert s.scalar(select(Resposta)) is None
    with pytest.raises(ErroAcesso):
        importar_coleta_excel(s, ciclo, arquivo, cenario["ana"])
    ws.cell(row=1, column=5, value="99.99")
    wb.save(arquivo)
    assert "diferentes do modelo" in importar_coleta_excel(s, ciclo, arquivo, admin).erros[0]


# --- Pendências e resposta conjunta -------------------------------------------------


def test_pendencia_de_concordancia_reabertura_e_resposta_conjunta(s, cenario):
    ciclo, ana, beto, admin, p2 = (cenario[k] for k in ("ciclo", "ana", "beto", "admin", "p2"))
    salvar_resposta(s, ciclo, p2, ana, respostas_padrao(s, ciclo), enviar=True)
    salvar_resposta(
        s, ciclo, p2, beto, respostas_padrao(s, ciclo, (1, 2, 3), (4, 5), (6,)), enviar=True
    )
    processar_ciclo(s, ciclo)
    pend = listar_pendencias(s, ciclo)
    linha = pend[pend["regra"] == "concordancia_baixa"].iloc[0]
    assert linha["programa"] == "000000002" and linha["status"] == "aberta"

    with pytest.raises(ErroAcesso):
        reabrir_para_resposta_conjunta(s, ciclo, "000000002", ana)
    reabrir_para_resposta_conjunta(s, ciclo, "000000002", admin, int(linha["id"]))
    assert any("reaberto" in a for a in avisos_do_gestor(s, ciclo, beto))
    assert (
        listar_pendencias(s, ciclo).set_index("id").loc[int(linha["id"]), "status"] == "resolvida"
    )

    conjunta = salvar_resposta(s, ciclo, p2, beto, respostas_padrao(s, ciclo), enviar=True)
    enviadas = s.scalars(
        select(Resposta).where(Resposta.programa_id == p2.id, Resposta.status == "enviada")
    ).all()
    assert enviadas == [conjunta]  # substituiu também a da Ana
    assert not any("reaberto" in a for a in avisos_do_gestor(s, ciclo, beto))
    _, resultado = processar_ciclo(s, ciclo)
    assert resultado.programas.loc["000000002", "decisao"] == "unico"


def test_excecao_e_correcao_de_codigo_valem_no_proximo_processamento(s, cenario):
    ciclo, admin = cenario["ciclo"], cenario["admin"]
    with pytest.raises(ValueError, match="Justificativa"):
        aceitar_excecao(s, ciclo, "000000002", " ", admin)
    aceitar_excecao(s, ciclo, "000000002", "Decisão registrada em reunião", admin)
    with pytest.raises(ValueError, match="não cadastrado"):
        corrigir_codigo(s, ciclo, "01234 : Programa Um", "000009999", admin)
    corrigir_codigo(s, ciclo, "01234 : Programa Um", "000000001", admin)
    correcoes, excecoes = ajustes_do_ciclo(s, ciclo)
    assert correcoes == {"01234 : Programa Um": "000000001"}
    assert excecoes == {"000000002": "Decisão registrada em reunião"}
