"""Reprocessamento histórico (§6.10) com dados fictícios."""

import pandas as pd
import pytest
from conftest import METAS, montar_coleta, resposta_padrao

from ods_core.banco.agregacao import agregar_processamento
from ods_core.banco.cadastros import criar_organizacao
from ods_core.banco.historico import (
    _diretoria_da_area,
    comparar_com_publicado,
    correcoes_por_nome,
    guardar_publicado,
    montar_ciclo_historico,
    resumo_comparacao,
)
from ods_core.banco.resultados import importar_coleta, processar_ciclo
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.parametros import Parametros

OBJ = [f"Objetivo {i}" for i in range(1, 18)]


def _linha(area, programa, gestor, rotulos, ano="2024", orc="1000.0"):
    base = {o: "Não aderente" for o in OBJ}
    base.update({f"Objetivo {o}": r for o, r in rotulos.items()})
    return {
        "Area": area,
        "Programa": programa,
        "Orçamento": orc,
        "Gestor": gestor,
        "Ano": ano,
        **base,
    }


@pytest.fixture
def s(tmp_path):
    m = criar_motor(f"sqlite:///{tmp_path / 'h.db'}")
    migrar(m)
    with fabrica_sessoes(m)() as sessao:
        yield sessao


def test_diretoria_pelo_prefixo_da_sigla():
    assert _diretoria_da_area("RS") == "RS"
    assert _diretoria_da_area("RS.GB") == "RS"
    assert _diretoria_da_area("AREA9.CD") == "DC"


def test_reprocessamento_guarda_publicado_e_compara(s):
    org = criar_organizacao(s, "Org")
    publicados = pd.DataFrame(
        [
            _linha(
                "AREA1.CD",
                "000000001 : Programa Um",
                "Ana",
                {7: "Alta", 9: "Média", 12: "Baixa", 13: "Baixa"},
            ),
            _linha("AREA1.CD", "000000002 : Programa Dois", "Beto", {6: "Alta"}),
            _linha("AREA1.CD", "000000002 : Programa Dois", "Caio", {6: "Alta"}),  # 2 linhas
            _linha("RS", "Programa sem código", "Dora", {3: "Alta"}),
        ]
    )
    areas = pd.DataFrame([{"Area": "AREA1.CD", "Ano": "2024", **{o: "Não aderente" for o in OBJ}}])
    coleta = montar_coleta(
        [
            {"programa": "000000001 : Programa Um", "gestor": "Ana", "itens": resposta_padrao()},
            {
                "programa": "000000002 : Programa Dois",
                "gestor": "Beto",
                "itens": resposta_padrao((6,), (8,), (11,)),
            },
            {
                "programa": "000000002 : Programa Dois",
                "gestor": "Caio",
                "itens": resposta_padrao((6,), (8,), (11,)),
            },
            {
                "programa": "000000009 : Não publicado",
                "gestor": "Eva",
                "itens": {m: "Não se Aplica" if i % 9 else "Baixa" for i, m in enumerate(METAS)},
            },
            {
                "programa": "Programa sem código",
                "gestor": "Dora",
                "itens": resposta_padrao((3,), (4,), (5,)),
            },
        ]
    )
    coleta.respostas["area"] = ["AREA1.CD"] * 4 + ["RS.GB"]
    ciclo = montar_ciclo_historico(s, org, 2024, publicados, coletas=[coleta])
    ciclo.parametros = {**ciclo.parametros, **Parametros(simulacoes_monte_carlo=500).como_dict()}
    codigos = {p.codigo: p for p in ciclo.programas}
    assert "000000009" in codigos  # respondeu mas não foi publicado: entra no cadastro
    assert codigos["000000002"].gestor_efetivo is None  # 2 linhas publicadas → indefinido
    assert codigos["000000001"].gestor_efetivo.nome == "Ana"
    sem_codigo = next(c for c in codigos if c.startswith("H2024"))
    assert codigos[sem_codigo].unidade.sigla == "RS"

    importar_coleta(s, ciclo, coleta)
    assert guardar_publicado(s, ciclo, publicados, areas) == 5 * 17
    corr = correcoes_por_nome(s, ciclo, list(coleta.respostas["programa_bruto"]))
    assert corr == {"Programa sem código": sem_codigo}
    proc, res = processar_ciclo(s, ciclo, correcoes_programa=corr)
    assert res.programas.loc["000000002", "decisao"] == "pendencia_gestor_efetivo"
    agregar_processamento(s, proc)
    comp = comparar_com_publicado(s, proc)
    um = comp[(comp["entidade"] == "000000001")].set_index("ods")
    assert um.loc[7, "publicado"] == "Alta" and um.loc[7, "situacao"] == "igual"
    assert set(comp[comp["entidade"] == "000000002"]["situacao"]) == {"sem resultado"}
    resumo = resumo_comparacao(comp).set_index("nivel")
    assert resumo.loc["programa", "entidades_publicadas"] == 3
