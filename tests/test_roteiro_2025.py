"""Ciclo 2025 completo com os arquivos FICTÍCIOS de ``demo/teste_2025/``.

Garante que os resultados esperados escritos em ``docs/roteiro_testes.md`` continuam
verdadeiros. Se este teste mudar, atualize o roteiro.
"""

from pathlib import Path

import pytest
from sqlalchemy import func, select

from ods_core.banco.agregacao import (
    agregar_processamento,
    processamento_visivel,
    publicar,
    tabela_niveis,
)
from ods_core.banco.cadastros import (
    criar_ciclo,
    criar_organizacao,
    importar_cadastro_excel,
    mudar_estado,
    obter_ou_criar_usuario,
)
from ods_core.banco.coleta import andamento, importar_coleta_excel, metas_do_ciclo, salvar_resposta
from ods_core.banco.modelos import Programa, Resposta, Usuario
from ods_core.banco.pendencias import (
    aceitar_excecao,
    listar_pendencias,
    reabrir_para_resposta_conjunta,
)
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.banco.resultados import processar_ciclo
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.referencia import base_padrao

PASTA = Path(__file__).resolve().parents[1] / "demo" / "teste_2025"
INCLUIDOS_1 = {"990000001", "990000002", "990000003", "990000004", "990000005", "990000006",
               "990000008", "990000012"}  # fmt: skip


def marcar(metas: list[str], alta: int, media: int, baixa: int) -> dict[str, str]:
    """Um ODS inteiro em Alta, um em Média, um em Baixa e o resto "Não se Aplica"."""
    cats = {alta: "Alta", media: "Média", baixa: "Baixa"}
    return {m: cats.get(int(m.split(".")[0]), "Não se Aplica") for m in metas}


@pytest.fixture(scope="module")
def ciclo_2025(tmp_path_factory):
    motor = criar_motor(f"sqlite:///{tmp_path_factory.mktemp('r2025') / 'app.db'}")
    migrar(motor)
    s = fabrica_sessoes(motor)()
    org = criar_organizacao(s, "Organização Fictícia")
    versao = importar_base_referencia(s, base_padrao())
    importar_criterios_padrao(s, org)
    admin = obter_ou_criar_usuario(s, org, "Admin Teste", "admin@exemplo.org", "administrador")
    ciclo = criar_ciclo(s, org, 2025, ref_versao_id=versao.id)  # parâmetros de fábrica
    s.commit()
    yield s, ciclo, admin
    s.close()


def _usuario(s, email):
    return s.scalar(select(Usuario).where(Usuario.email == email))


def _programa(s, ciclo, codigo):
    return s.scalar(
        select(Programa).where(Programa.ciclo_id == ciclo.id, Programa.codigo == codigo)
    )


def test_1_cadastro_com_erros_e_recusado(ciclo_2025):
    s, ciclo, _ = ciclo_2025
    rel = importar_cadastro_excel(s, ciclo, PASTA / "cadastro_2025_com_erros.xlsx")
    assert rel.erros == [
        "programas linha 2: código inválido '12345'",
        "programas linha 3: unidade 'NAO_EXISTE' não listada",
        "programas linha 4: gestor 'fantasma@exemplo.org' não listado na aba gestores",
    ]
    assert s.scalar(select(func.count(Programa.id))) == 0


def test_2_cadastro_correto(ciclo_2025):
    s, ciclo, _ = ciclo_2025
    rel = importar_cadastro_excel(s, ciclo, PASTA / "cadastro_2025.xlsx")
    assert rel.ok and (rel.unidades, rel.gestores, rel.programas) == (6, 12, 12)
    mudar_estado(s, ciclo, "coleta_aberta")
    s.commit()


def test_3_respostas_com_erros_sao_recusadas(ciclo_2025):
    s, ciclo, admin = ciclo_2025
    rel = importar_coleta_excel(s, ciclo, PASTA / "respostas_2025_com_erros.xlsx", admin)
    assert rel.erros == [
        "Linha 2: programa '990009999' não cadastrado no ciclo.",
        "Linha 3: resposta vazia ou inválida em 1 meta(s): 1.1",
        "Linha 4: resposta vazia ou inválida em 1 meta(s): 1.a",
    ]
    assert s.scalar(select(func.count(Resposta.id))) == 0


def test_4_respostas_corretas_e_andamento(ciclo_2025):
    s, ciclo, admin = ciclo_2025
    rel = importar_coleta_excel(s, ciclo, PASTA / "respostas_2025.xlsx", admin)
    assert rel.ok and rel.respostas == 15
    s.commit()
    tab = andamento(s, ciclo)  # uma linha por (programa, respondente)
    assert len(tab) == 16
    assert tab["situacao"].value_counts().to_dict() == {"enviado": 15, "não iniciado": 1}
    assert list(tab.loc[tab["situacao"] == "não iniciado", "programa"]) == ["990000012"]


def test_4b_gestor_04_responde_o_012_pelo_questionario(ciclo_2025):
    """Bloco 5 do roteiro: ODS 13 Alta, 11 Média, 15 Baixa, demais Não se Aplica."""
    s, ciclo, _ = ciclo_2025
    salvar_resposta(
        s, ciclo, _programa(s, ciclo, "990000012"), _usuario(s, "teste04@exemplo.org"),
        marcar(metas_do_ciclo(s, ciclo), 13, 11, 15), enviar=True,
    )  # fmt: skip
    s.commit()
    assert set(andamento(s, ciclo)["situacao"]) == {"enviado"}


def test_5_primeiro_processamento(ciclo_2025):
    s, ciclo, _ = ciclo_2025
    _, res = processar_ciclo(s, ciclo)
    s.commit()
    prog = res.programas
    assert set(prog.index[prog["situacao"] == "incluido"]) == INCLUIDOS_1
    assert prog.loc["990000007", "situacao"] == "excluido_nao_significativo"
    assert prog.loc["990000007", "p_monte_carlo"] == pytest.approx(0.36, abs=0.01)
    assert prog.loc["990000008", "decisao"] == "gestor_efetivo"
    assert prog.loc["990000008", "menor_concordancia"] == pytest.approx(0.944, abs=0.001)
    for codigo, conc in (("990000009", 0.553), ("990000010", 0.715)):
        assert prog.loc[codigo, "situacao"] == "pendente"
        assert prog.loc[codigo, "menor_concordancia"] == pytest.approx(conc, abs=0.001)
    assert "990000011" not in prog.index
    oc = res.ocorrencias
    descarte = oc[oc["regra"] == "todas_nao_se_aplica"]
    assert list(descarte["programa"]) == ["990000011"]
    alertas = oc[oc["tipo"] == "alerta"]
    assert sorted(alertas["programa"]) == ["990000001", "990000003", "990000004"]
    pend = listar_pendencias(s, ciclo)
    assert sorted(pend["programa"]) == ["990000009", "990000010"]
    assert set(pend["status"]) == {"aberta"}


def test_6_resolver_pendencias_e_resposta_conjunta(ciclo_2025):
    s, ciclo, admin = ciclo_2025
    pend = listar_pendencias(s, ciclo).set_index("programa")
    reabrir_para_resposta_conjunta(s, ciclo, "990000009", admin, int(pend.loc["990000009", "id"]))
    with pytest.raises(ValueError):
        aceitar_excecao(s, ciclo, "990000010", "  ", admin)
    aceitar_excecao(
        s, ciclo, "990000010", "Teste: divergência conhecida", admin,
        int(pend.loc["990000010", "id"]),
    )  # fmt: skip
    s.commit()
    tab = andamento(s, ciclo)
    assert tab.loc[tab["programa"] == "990000009", "reaberto"].all()
    # Resposta conjunta do 990000009, enviada pelo Gestor 09 (padrão sugerido no roteiro)
    salvar_resposta(
        s, ciclo, _programa(s, ciclo, "990000009"), _usuario(s, "teste09@exemplo.org"),
        marcar(metas_do_ciclo(s, ciclo), 6, 15, 14), enviar=True,
    )  # fmt: skip
    s.commit()
    enviadas = s.scalars(
        select(Resposta).where(Resposta.ciclo_id == ciclo.id, Resposta.status == "enviada")
    ).all()
    assert len(enviadas) == 15  # as 2 do 009 viram 1 conjunta
    tab = andamento(s, ciclo).set_index("gestor")
    assert not tab.loc[tab["programa"] == "990000009", "reaberto"].any()
    # A conjunta substitui as duas; o Gestor 10 volta a "não iniciado" (roteiro 6.8)
    assert tab.loc[tab["programa"] == "990000009", "situacao"].to_dict() == {
        "Gestor Teste 09": "enviado", "Gestor Teste 10": "não iniciado"}  # fmt: skip


def test_7_segundo_processamento(ciclo_2025):
    s, ciclo, _ = ciclo_2025
    proc, res = processar_ciclo(s, ciclo)
    s.commit()
    prog = res.programas
    incluidos = INCLUIDOS_1 | {"990000009", "990000010"}
    assert set(prog.index[prog["situacao"] == "incluido"]) == incluidos
    assert prog.loc["990000009", "n_respondentes"] == 1
    assert prog.loc["990000010", "decisao"] == "excecao"  # usa a resposta do gestor efetivo (11)
    assert listar_pendencias(s, ciclo).empty
    rot = res.rotulos.set_index(["codigo", "ods"])["rotulo"]
    assert rot[("990000012", 13)] == "Alta"
    assert (rot[("990000012", 11)], rot[("990000012", 15)]) == ("Média", "Baixa")
    # Caso para a revisão manual do roteiro: ODS 7 marcado "Alta", rótulo automático "Baixa"
    assert rot[("990000001", 7)] == "Baixa"
    assert rot[("990000008", 7)] == "Alta"


def test_8_agregacao_e_publicacao(ciclo_2025):
    s, ciclo, admin = ciclo_2025
    from ods_core.banco.pendencias import ultimo_processamento

    proc = ultimo_processamento(s, ciclo)
    assert agregar_processamento(s, proc) == 7  # 6 unidades + organização
    niveis = tabela_niveis(s, proc)
    assert set(niveis["sigla"]) == {"DTA", "STA1", "DEP1", "DEP2", "DTB", "AREB1", "ORG"}
    gestor = _usuario(s, "teste01@exemplo.org")
    assert processamento_visivel(s, ciclo, gestor) is None  # antes de publicar
    for passo in ("coleta_fechada", "em_processamento", "em_revisao"):
        mudar_estado(s, ciclo, passo, admin.id)
    publicar(s, ciclo, proc, admin)
    s.commit()
    assert ciclo.estado == "publicado"
    assert processamento_visivel(s, ciclo, gestor).id == proc.id
