"""Mapa de aderência do painel: nomes longos não podem espremer o gráfico (melhoria M1)."""

import pandas as pd

from ods_app.paginas.painel import NOME_MAXIMO, _matriz, encurtar


def test_encurtar():
    assert encurtar("curto") == "curto"
    longo = "Programa " + "muito " * 30 + "longo"
    curto = encurtar(longo)
    assert len(curto) == NOME_MAXIMO and curto.endswith("…")


def test_matriz_encurta_o_eixo_e_mantem_o_nome_completo_no_mouse():
    longo = "000000001 – " + "Pesquisa e Monitoramento " * 6
    parecido = "000000001 – " + "Pesquisa e Monitoramento " * 5 + "outro final"
    df = pd.DataFrame(
        [(n, o, "Alta") for n in (longo, parecido, "000000002 – Curto") for o in (1, 2)],
        columns=["programa", "ods", "rotulo"],
    )
    fig = _matriz(df, "programa", "teste")
    eixo = fig.layout.yaxis
    assert max(len(t) for t in eixo.ticktext) <= NOME_MAXIMO
    assert len(set(fig.data[0].y)) == 3  # nomes que encurtam igual continuam separados
    assert longo in {c[0] for c in fig.data[0].customdata}
