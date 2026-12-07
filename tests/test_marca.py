from pathlib import Path

from ods_app import marca

ESTATICOS = Path(__file__).parents[1] / "src" / "ods_app" / "static"


def test_roda_tem_uma_fatia_por_ods():
    assert len(marca.CORES_ODS) == 18
    assert marca.roda().count("<path ") == 18
    assert marca.logo_menu().count("<path ") == 18


def test_regua_tem_os_18_icones_e_eles_existem():
    faixa = marca.faixa_topo()
    for n in range(1, 19):
        assert f'src="{marca.icone(n)}"' in faixa
        arquivo = ESTATICOS / marca.icone(n).removeprefix("app/static/")
        assert arquivo.is_file(), arquivo


def test_arquivo_icone_aponta_para_os_estaticos():
    assert marca.arquivo_icone(18) == ESTATICOS / "ods" / "18.png"


def test_icones_vao_no_pacote_instalado():
    """A imagem Docker instala o pacote: sem package-data, os ícones não iriam junto."""
    import tomllib

    raiz = Path(__file__).parents[1]
    dados = tomllib.loads((raiz / "pyproject.toml").read_text())
    padroes = dados["tool"]["setuptools"]["package-data"]["ods_app"]
    base = raiz / "src" / "ods_app"
    incluidos = {p for padrao in padroes for p in base.glob(padrao)}
    assert {marca.arquivo_icone(n) for n in range(1, 19)} <= incluidos
