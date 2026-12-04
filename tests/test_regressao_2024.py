"""Regressão sobre o export real de 2024 (§9.1).

Usa a planilha em ``dados_privados/`` e, por isso, só roda no computador do
mantenedor: no GitHub (CI) a pasta não existe e os testes são pulados.
"""

from collections import Counter
from pathlib import Path

import pytest

from ods_core.constantes import NAO_SE_APLICA, normalizar_categoria
from ods_core.leitura import ler_export_cognito
from ods_core.limpeza import limpar
from ods_core.metas import METAS_POR_ODS, ods_da_meta
from ods_core.parametros import Parametros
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


@pytest.mark.skip(reason="aguardando a lista oficial de programas publicados/excluídos em 2024")
def test_publicados_69_excluidos_14():
    """§9.1: reproduzir a exclusão dos 14 não significativos e a inclusão dos 69 publicados."""
