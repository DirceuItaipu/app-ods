"""Regressão sobre o export real de 2024 (§9.1).

Usa a planilha em ``dados_privados/`` e, por isso, só roda no computador do
mantenedor: no GitHub (CI) a pasta não existe e os testes são pulados.
"""

from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from ods_core.constantes import NAO_SE_APLICA, normalizar_categoria
from ods_core.leitura import ler_export_cognito, separar_programa
from ods_core.limpeza import limpar
from ods_core.metas import METAS_POR_ODS, ods_da_meta
from ods_core.parametros import Parametros
from ods_core.pipeline import EXCLUIDO, INCLUIDO, processar
from ods_core.significancia import testar_respostas

ARQUIVO = (
    Path(__file__).resolve().parents[1]
    / "dados_privados"
    / "QuestionárioDeAderênciaAODSPorProgramas2024.xlsx"
)

pytestmark = [
    pytest.mark.dados_reais,
    pytest.mark.skipif(not ARQUIVO.exists(), reason="dados reais ausentes (normal no CI)"),
]


@pytest.fixture(scope="module")
def coleta():
    return ler_export_cognito(ARQUIVO)


@pytest.fixture(scope="module")
def limpeza(coleta):
    return limpar(coleta)


def _codigos(limpeza, regra, tipo):
    return sorted(
        o.programa or "?" for o in limpeza.ocorrencias if o.regra == regra and o.tipo == tipo
    )


def test_estrutura(coleta):
    assert len(coleta.respostas) == 93
    assert Counter(ods_da_meta(m) for m in coleta.metas) == Counter(METAS_POR_ODS)


# Este arquivo vai para o GitHub: nada de códigos ou nomes reais, só contagens.


def test_envios_duplicados_da_especificacao(limpeza):
    # §13: envios duplicados do mesmo gestor em três programas distintos
    duplicados = _codigos(limpeza, "envio_duplicado", "descarte")
    assert len(duplicados) == 3
    assert len(set(duplicados)) == 3


def test_resposta_100_nao_se_aplica(coleta, limpeza):
    # §13: há um único envio 100% "Não se Aplica", de um dos programas com envio
    # duplicado. Como o envio mais recente do mesmo gestor NÃO é 100% NA, a regra
    # "vale o mais recente" já o descarta.
    itens = coleta.itens.map(normalizar_categoria)
    todas_na = itens.index[(itens == NAO_SE_APLICA).all(axis=1)]
    assert len(todas_na) == 1
    codigo = coleta.respostas.loc[todas_na[0], "programa_codigo"]
    assert codigo in _codigos(limpeza, "envio_duplicado", "descarte")
    assert limpeza.respostas.loc[todas_na[0], "situacao"] == "descartada"


def test_codigos_invalidos_viram_pendencia(limpeza):
    # §13: código truncado, número de contrato e programas sem código
    assert len(_codigos(limpeza, "codigo", "pendencia")) == 4


def test_significancia_92_respostas(coleta):
    # §13: 92 respostas testáveis (93 menos a 100% "Não se Aplica").
    itens = coleta.itens.map(normalizar_categoria)
    itens = itens[~(itens == NAO_SE_APLICA).all(axis=1)]
    tabela, _ = testar_respostas(itens, Parametros())
    assert len(tabela) == 92
    assert tabela["testavel"].all()
    assert (~tabela["significativo"]).sum() == 17
    # §13 relata que o Monte Carlo mudou a decisão em 1 de 92 respostas. Com 10.000
    # simulações a única resposta limítrofe (p assintótico ≈ 0,047) fica abaixo de 0,05;
    # com 2.000 simulações (padrão do R) ela passa de 0,05 em ~12% das sementes.
    assintotico = tabela["p_assintotico"] < 0.05
    assert (assintotico != tabela["significativo"]).sum() <= 1


# --- §9.1 / §9.3: comparação com a tabela publicada (ods programas) --------------
#
# A publicação de 2024 inclui decisões manuais do início da metodologia (programas
# multirrespondentes publicados com uma linha por gestor). Por isso ela é referência
# para divergências, não gabarito: comparamos só os programas que o app decide.

PUBLICADOS = ARQUIVO.parent / "publicados_2023_2024.csv"


@pytest.fixture(scope="module")
def resultado(coleta):
    return processar(coleta)


@pytest.fixture(scope="module")
def codigos_publicados_2024():
    if not PUBLICADOS.exists():
        pytest.skip("tabela publicada ausente")
    p = pd.read_csv(PUBLICADOS, sep=";", dtype=str)
    p = p[p["Ano"] == "2024"]
    return {separar_programa(t)[0] for t in p["Programa"]} - {None}


def test_inclusao_coincide_com_publicacao(resultado, codigos_publicados_2024):
    """Todo programa incluído pelo app foi publicado e todo excluído não foi."""
    prog = resultado.programas
    decididos = prog[prog["situacao"].isin([INCLUIDO, EXCLUIDO])]
    assert len(decididos) == 69
    publicado = decididos.index.isin(list(codigos_publicados_2024))
    incluido = (decididos["situacao"] == INCLUIDO).to_numpy()
    assert (publicado == incluido).all()
    assert incluido.sum() == 56


def test_14_exclusoes(resultado):
    """13 programas decididos + 1 de código truncado (pendência de código) não significativos."""
    prog = resultado.programas
    resp = resultado.limpeza.respostas
    pendentes_codigo = resp.index[resp["situacao"] == "pendente"]
    teste, _ = testar_respostas(resultado.limpeza.itens.loc[pendentes_codigo])
    assert (prog["situacao"] == EXCLUIDO).sum() == 13
    assert (~teste["significativo"]).sum() == 1
    assert (prog["situacao"] == EXCLUIDO).sum() + (~teste["significativo"]).sum() == 14


def test_multirrespondentes_ficam_pendentes_mas_foram_publicados(
    resultado, codigos_publicados_2024
):
    """Divergência esperada (§13): publicados em 2024 sem a regra padronizada."""
    pendentes = resultado.programas.index[resultado.programas["situacao"] == "pendente"]
    assert len(pendentes) == 8
    assert all(c in codigos_publicados_2024 for c in pendentes)
