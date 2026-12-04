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


# --- §9.3: rótulos automáticos × rótulos publicados ------------------------------

_NORMALIZA = {"alta": "Alta", "media": "Média", "baixa": "Baixa", "nao aderente": "Não aderente"}


@pytest.fixture(scope="module")
def rotulos_publicados_2024():
    from ods_core.constantes import chave_texto

    if not PUBLICADOS.exists():
        pytest.skip("tabela publicada ausente")
    p = pd.read_csv(PUBLICADOS, sep=";", dtype=str)
    p = p[p["Ano"] == "2024"].copy()
    p["codigo"] = [separar_programa(t)[0] for t in p["Programa"]]
    # Programas publicados com mais de uma linha (um por gestor) não entram (§13).
    p = p[p["codigo"].notna() & ~p["codigo"].duplicated(keep=False)].set_index("codigo")
    rot = p[[f"Objetivo {i}" for i in range(1, 18)]].map(lambda v: _NORMALIZA[chave_texto(v)])
    rot.columns = range(1, 18)
    return rot.stack().rename("publicado")


def test_rotulos_automaticos_concordam_com_publicados(resultado, rotulos_publicados_2024):
    """Esperado < 100%: os rótulos de 2024 tiveram decisões manuais (§9.3)."""
    auto = resultado.rotulos.set_index(["codigo", "ods"])["rotulo"]
    juntos = pd.concat([auto, rotulos_publicados_2024], axis=1, join="inner")
    assert juntos.index.get_level_values(0).nunique() == 55
    concordancia = (juntos["rotulo"] == juntos["publicado"]).mean()
    assert concordancia >= 0.90, f"concordância caiu para {concordancia:.1%}"


# --- Fase 3: o mesmo resultado passando pelo banco -------------------------------


def test_processamento_pelo_banco_igual_ao_direto(tmp_path, coleta, resultado):
    from ods_core.banco.cadastros import criar_ciclo, criar_organizacao
    from ods_core.banco.resultados import importar_coleta, processar_ciclo
    from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

    motor = criar_motor(f"sqlite:///{tmp_path / 'regressao.db'}")
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        ciclo = criar_ciclo(s, criar_organizacao(s, "Teste"), 2024)
        respostas = importar_coleta(s, ciclo, coleta)
        _, pelo_banco = processar_ciclo(s, ciclo)
        s.commit()
    # Os ids mudam (id do banco × id do Cognito); as decisões e os rótulos não.
    assert len(respostas) == 93
    direto = resultado.programas["situacao"].sort_index()
    assert pelo_banco.programas["situacao"].sort_index().equals(direto)
    a = resultado.rotulos.set_index(["codigo", "ods"])["rotulo"].sort_index()
    b = pelo_banco.rotulos.set_index(["codigo", "ods"])["rotulo"].sort_index()
    assert a.equals(b)


# --- Fase 6: reprocessamento histórico (DC + RS 2024) ------------------------------

RS = ARQUIVO.parent / "QuestionarioRS_2023_2024.xlsx"
AREAS = ARQUIVO.parent / "publicados_areas_2023_2024.csv"
DIRETORIAS = ARQUIVO.parent / "publicados_diretorias_2023_2024.csv"


def test_reprocessamento_2024_concorda_com_o_publicado(tmp_path):
    if not (RS.exists() and AREAS.exists() and PUBLICADOS.exists()):
        pytest.skip("arquivos do reprocessamento ausentes")
    from ods_core.banco.cadastros import criar_organizacao
    from ods_core.banco.historico import ler_publicado, reprocessar_ano, resumo_comparacao
    from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

    motor = criar_motor(f"sqlite:///{tmp_path / 'h.db'}")
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        org = criar_organizacao(s, "Teste")
        _, comp = reprocessar_ano(
            s,
            org,
            2024,
            [(str(ARQUIVO), None), (str(RS), 2024)],
            ler_publicado(PUBLICADOS),
            ler_publicado(AREAS),
            ler_publicado(DIRETORIAS),
        )
    resumo = resumo_comparacao(comp).set_index("nivel")
    assert resumo.loc["programa", "entidades_reprocessadas"] == 77
    assert resumo.loc["programa", "concordancia"] >= 0.88
    assert resumo.loc["unidade", "concordancia"] >= 0.70


DC_2023 = ARQUIVO.parent / "QuestionárioDeAderênciaAODSPorProgramas.xlsx"  # export oficial DC 2023


def test_reprocessamento_2023_concorda_com_o_publicado(tmp_path):
    if not (DC_2023.exists() and RS.exists() and AREAS.exists() and PUBLICADOS.exists()):
        pytest.skip("arquivos do reprocessamento 2023 ausentes")
    from ods_core.banco.cadastros import criar_organizacao
    from ods_core.banco.historico import ler_publicado, reprocessar_ano, resumo_comparacao
    from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

    motor = criar_motor(f"sqlite:///{tmp_path / 'h23.db'}")
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        org = criar_organizacao(s, "Teste")
        _, comp = reprocessar_ano(
            s,
            org,
            2023,
            [(str(DC_2023), None), (str(RS), 2023)],
            ler_publicado(PUBLICADOS),
            ler_publicado(AREAS),
            ler_publicado(DIRETORIAS),
        )
    resumo = resumo_comparacao(comp).set_index("nivel")
    assert resumo.loc["programa", "entidades_reprocessadas"] == 50
    assert resumo.loc["programa", "concordancia"] >= 0.88
    assert resumo.loc["unidade", "entidades_reprocessadas"] == 9
