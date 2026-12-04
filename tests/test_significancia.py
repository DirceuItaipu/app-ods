import numpy as np
import pandas as pd
import pytest
from conftest import METAS, montar_coleta, resposta_padrao
from scipy import stats

from ods_core.constantes import ALTA, BAIXA, CATEGORIAS, NAO_SE_APLICA
from ods_core.parametros import Parametros
from ods_core.pipeline import EXCLUIDO, INCLUIDO, processar
from ods_core.significancia import (
    gerador_para,
    tabela_contingencia,
    testar_respostas,
    testar_tabela,
)


def test_tabela_contingencia():
    t = tabela_contingencia(pd.Series(resposta_padrao(), index=METAS))
    assert t.shape == (17, 4)
    assert list(t.columns) == list(CATEGORIAS)
    assert t.loc[7, ALTA] == 5  # as 5 metas do ODS 7
    assert t.to_numpy().sum() == 169


def test_p_assintotico_igual_ao_scipy():
    tabela = np.array([[10, 2, 3], [1, 8, 4], [2, 3, 9], [5, 5, 1]])
    r = testar_tabela(tabela, 2000, np.random.default_rng(0))
    qui2, p, gl, _ = stats.chi2_contingency(tabela, correction=False)
    assert r["qui2"] == pytest.approx(qui2)
    assert r["gl"] == gl
    assert r["p_assintotico"] == pytest.approx(p)


def test_monte_carlo_proximo_do_assintotico_em_tabela_grande():
    tabela = np.array([[60, 40, 30], [35, 55, 40], [30, 35, 70]])
    r = testar_tabela(tabela, 20_000, np.random.default_rng(1))
    assert r["p_monte_carlo"] == pytest.approx(r["p_assintotico"], abs=0.01) or (
        r["p_assintotico"] < 1e-4 and r["p_monte_carlo"] < 1e-3
    )


def test_monte_carlo_menor_p_possivel():
    # Associação perfeita: nenhuma tabela simulada é tão extrema → p = 1/(B+1)
    tabela = np.array([[20, 0], [0, 20]])
    r = testar_tabela(tabela, 999, np.random.default_rng(2))
    assert r["p_monte_carlo"] == pytest.approx(1 / 1000)


def test_colunas_vazias_sao_retiradas():
    com_zero = np.array([[5, 0, 1], [1, 0, 5]])
    sem_zero = np.array([[5, 1], [1, 5]])
    a = testar_tabela(com_zero, 500, np.random.default_rng(3))
    b = testar_tabela(sem_zero, 500, np.random.default_rng(3))
    assert a["n_categorias"] == 2
    assert a["qui2"] == pytest.approx(b["qui2"])
    assert a["p_monte_carlo"] == b["p_monte_carlo"]


def test_uma_so_categoria_nao_e_testavel():
    itens = pd.DataFrame([{m: BAIXA for m in METAS}], index=["r1"])
    tabela, log = testar_respostas(itens, Parametros(simulacoes_monte_carlo=100))
    assert not tabela.loc["r1", "testavel"]
    assert not tabela.loc["r1", "significativo"]
    assert log[0].regra == "sem_variacao"


def test_reprodutivel_com_semente_fixa_e_independente_do_lote():
    padrao = resposta_padrao()
    ruido = {m: (BAIXA if i % 7 == 0 else NAO_SE_APLICA) for i, m in enumerate(METAS)}
    itens = pd.DataFrame([padrao, ruido], index=["r1", "r2"])
    p = Parametros(simulacoes_monte_carlo=500)
    lote, _ = testar_respostas(itens, p)
    sozinho, _ = testar_respostas(itens.loc[["r2"]], p)
    assert lote.loc["r2", "p_monte_carlo"] == sozinho.loc["r2", "p_monte_carlo"]
    de_novo, _ = testar_respostas(itens, p)
    pd.testing.assert_frame_equal(lote, de_novo)
    # mesma resposta com outro identificador → mesmo p-valor
    outro_id, _ = testar_respostas(itens.rename(index={"r2": "outro"}), p)
    assert outro_id.loc["outro", "p_monte_carlo"] == lote.loc["r2", "p_monte_carlo"]
    assert gerador_para("r2", 1).random() != gerador_para("r2", 2).random()


def test_pipeline_inclui_significativo_e_exclui_aleatorio():
    # Resposta "espalhada" sem relação com o ODS → não significativa
    rng = np.random.default_rng(5)
    espalhada = {m: rng.choice([BAIXA, NAO_SE_APLICA], p=[0.15, 0.85]) for m in METAS}
    espalhada[METAS[0]] = ALTA
    coleta = montar_coleta(
        [
            {"programa": "000000001 : Concentrado", "gestor": "Ana", "itens": resposta_padrao()},
            {"programa": "000000002 : Espalhado", "gestor": "Beto", "itens": espalhada},
        ]
    )
    r = processar(coleta, parametros=Parametros(simulacoes_monte_carlo=2000))
    assert r.programas.loc["000000001", "situacao"] == INCLUIDO
    assert r.programas.loc["000000002", "situacao"] == EXCLUIDO
    exclusoes = r.ocorrencias[r.ocorrencias["tipo"] == "exclusao"]
    assert list(exclusoes["programa"]) == ["000000002"]
    assert r.registro["parametros"]["semente"] == 12345
    assert NAO_SE_APLICA in CATEGORIAS
