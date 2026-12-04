import pandas as pd
import pytest

from ods_core.constantes import chave_texto, formatar_nome, normalizar_categoria
from ods_core.leitura import ErroFormato, converter_orcamento, ler_export_cognito, separar_programa
from ods_core.metas import codigo_meta_da_coluna, ordenar_metas


@pytest.mark.parametrize(
    "coluna, esperado",
    [
        ("Objetivo1ErradicaçãoDaPobreza__11Até2030ErradicarAPobreza", "1.1"),
        ("Objetivo1ErradicaçãoDaPobreza__1aGarantirUmaMobilização", "1.a"),
        ("Objetivo8EmpregoDecente__810FortalecerACapacidade", "8.10"),
        ("Objetivo11Cidades__111Até2030GarantirOAcesso", "11.1"),
        ("Objetivo11Cidades__11cApoiarOsPaíses", "11.c"),
        ("Objetivo16Paz__1610AssegurarOAcesso", "16.10"),
        ("Objetivo17Parcerias__1719Até2030ValerSe", "17.19"),
        ("ÁreaGestora", None),
        ("Entry_Status", None),
    ],
)
def test_codigo_meta_da_coluna(coluna, esperado):
    assert codigo_meta_da_coluna(coluna) == esperado


def test_ordenar_metas():
    esperado = ["1.2", "1.10", "1.a", "1.b", "2.1"]
    assert ordenar_metas(["1.a", "1.10", "2.1", "1.2", "1.b"]) == esperado


@pytest.mark.parametrize(
    "valor, esperado",
    [
        ("Alta", "Alta"),
        (" alta ", "Alta"),
        ("MEDIA", "Média"),
        ("Baixa ", "Baixa"),
        ("não se aplica", "Não se Aplica"),
        ("Nao se aplica", "Não se Aplica"),
        ("talvez", None),
        (None, None),
        (float("nan"), None),
    ],
)
def test_normalizar_categoria(valor, esperado):
    assert normalizar_categoria(valor) == esperado


def test_formatar_nome():
    assert formatar_nome("MARIA  DA SILVA") == "Maria da Silva"
    assert formatar_nome("João de Souza") == "João de Souza"
    assert chave_texto("  JOÃO   Souza ") == "joao souza"


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("000012345 : Programa X", ("000012345", "Programa X")),
        ("01234 : Programa Y", ("01234", "Programa Y")),
        ("1234567890 - PROGRAMA Z", ("1234567890", "PROGRAMA Z")),
        ("MODELAGEM SEM CODIGO", (None, "MODELAGEM SEM CODIGO")),
    ],
)
def test_separar_programa(texto, esperado):
    assert separar_programa(texto) == esperado


def test_converter_orcamento():
    assert converter_orcamento("123456.78") == 123456.78
    assert converter_orcamento("1.234.567,89") == 1234567.89
    assert converter_orcamento(10) == 10.0
    assert pd.isna(converter_orcamento("abc"))


def _planilha(tmp_path, colunas, linhas):
    caminho = tmp_path / "export.xlsx"
    pd.DataFrame(linhas, columns=colunas).to_excel(caminho, index=False)
    return caminho


COLUNAS = [
    "Formulario_Id", "ÁreaGestora", "ProgramaAção", "OrçamentoExecutadoUSD", "Gestor",
    "Objetivo1Pobreza__11Até2030Erradicar", "Objetivo1Pobreza__1aGarantir",
    "Objetivo8Emprego__810Fortalecer", "Entry_Status", "Entry_DateSubmitted",
]  # fmt: skip


def test_ler_export_cognito(tmp_path):
    caminho = _planilha(
        tmp_path,
        COLUNAS,
        [
            [
                1,
                "AAAA.BB",
                "000000001 : Prog",
                "1500.50",
                "ANA SOUZA",
                "Alta",
                "Baixa",
                "Não se Aplica",
                "Submitted",
                "2024-06-01 10:00",
            ],
            [
                2,
                "AAAA.BB",
                "000000002 : Outro",
                "200",
                "Beto Lima",
                "Média",
                "Alta ",
                "Alta",
                "Submitted",
                "2024-06-02 10:00",
            ],
        ],  # fmt: skip
    )
    coleta = ler_export_cognito(caminho)
    assert coleta.metas == ["1.1", "1.a", "8.10"]
    assert list(coleta.respostas.index) == ["1", "2"]
    assert coleta.respostas.loc["1", "programa_codigo"] == "000000001"
    assert coleta.respostas.loc["1", "orcamento"] == 1500.50
    assert coleta.itens.loc["2", "1.a"] == "Alta "  # leitura não altera valores


def test_ler_export_recusa_formato_errado(tmp_path):
    caminho = _planilha(tmp_path, ["Formulario_Id", "Outra"], [[1, "x"]])
    with pytest.raises(ErroFormato, match="colunas ausentes"):
        ler_export_cognito(caminho)
