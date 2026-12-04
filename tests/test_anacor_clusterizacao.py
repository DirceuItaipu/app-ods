import numpy as np
import pandas as pd
import pytest
from conftest import METAS, resposta_padrao
from scipy import stats

from ods_core.anacor import anacor, preparar_tabela, residuos_ajustados
from ods_core.classificacao import NAO_ADERENTE, classificar
from ods_core.clusterizacao import (
    escolher_k,
    hartigan_wong,
    k_por_inercia,
    particionar,
    silhueta_media,
    ward_ponderado,
)
from ods_core.constantes import ALTA, BAIXA, MEDIA, NAO_SE_APLICA
from ods_core.parametros import Parametros


def _tabela(seed=0):
    rng = np.random.default_rng(seed)
    t = rng.integers(0, 8, (17, 4))
    t[:, 3] += 6
    return pd.DataFrame(t, index=range(1, 18), columns=[ALTA, MEDIA, BAIXA, NAO_SE_APLICA])


# --- ANACOR --------------------------------------------------------------------


def test_inercia_total_igual_qui2_sobre_n():
    t = _tabela()
    ca = anacor(preparar_tabela(t, False), 2)
    qui2 = stats.chi2_contingency(t, correction=False)[0]
    assert ca.inercia_total == pytest.approx(qui2 / t.to_numpy().sum())
    assert len(ca.autovalores) == 3
    assert ca.percentual_inercia.sum() == pytest.approx(100)


def test_coordenadas_centradas_e_formula_de_transicao():
    t = preparar_tabela(_tabela(1), False)
    ca = anacor(t, 2)
    # média ponderada das coordenadas = 0
    assert (ca.massas_linha.to_numpy() @ ca.linhas.to_numpy()) == pytest.approx([0, 0], abs=1e-12)
    # linha = perfil-linha · coordenadas-coluna / √autovalor
    perfis = (t.div(t.sum(axis=1), axis=0)).to_numpy()
    esperado = perfis @ ca.colunas.to_numpy() / np.sqrt(ca.autovalores[:2])
    assert ca.linhas.to_numpy() == pytest.approx(esperado)


def test_convencao_de_sinal_do_factominer():
    t = preparar_tabela(_tabela(2), False)
    ca = anacor(t, 2)
    padrao = ca.colunas.to_numpy() * np.sqrt(ca.massas_coluna.to_numpy())[:, None]
    assert (padrao.sum(axis=0) > 0).all()


def test_proporcoes_e_colunas_vazias():
    t = _tabela(3)
    t[MEDIA] = 0
    p = preparar_tabela(t, True)
    assert MEDIA not in p.columns
    assert p.sum(axis=1).to_numpy() == pytest.approx(np.ones(17))


def test_residuos_ajustados():
    t = pd.DataFrame([[10, 0], [0, 10]])
    r = residuos_ajustados(t)
    assert r.iloc[0, 0] == pytest.approx(np.sqrt(20))  # (10−5)/√(5·½·½)


# --- Ward, k-means e escolha de k ---------------------------------------------


def test_ward_ponderado_exemplo_manual():
    x = np.array([[0.0], [1.0], [10.0]])
    arv = ward_ponderado(x, np.ones(3))
    a, b, h = arv.fusoes[0]
    assert {a, b} == {0, 1}
    assert h == pytest.approx(1 * 1 / 3 / 2)  # d²·wᵢwⱼ/W/(wᵢ+wⱼ)
    assert list(arv.cortar(2)) == [0, 0, 1]
    # soma das alturas = inércia total (variância ponderada pelo peso relativo)
    assert arv.alturas.sum() == pytest.approx(((x - x.mean()) ** 2).sum() / 3)


def test_hartigan_wong_grupos_separados():
    rng = np.random.default_rng(0)
    x = np.vstack([rng.normal(0, 0.1, (8, 2)), rng.normal(5, 0.1, (8, 2))])
    grupos, centros = hartigan_wong(x, np.array([[1.0, 1.0], [4.0, 4.0]]))
    assert set(grupos[:8]) == {0} and set(grupos[8:]) == {1}
    assert centros[1] == pytest.approx(x[8:].mean(axis=0))


def test_particionar_numera_pela_primeira_coordenada():
    x = np.array([[5.0, 0], [5.1, 0], [-3.0, 0], [-3.1, 0], [0.0, 1], [0.1, 1]])
    grupos, centros, _ = particionar(x, np.ones(6), 3)
    assert list(grupos) == [3, 3, 1, 1, 2, 2]
    assert (np.diff(centros[:, 0]) > 0).all()


def test_silhueta_media():
    x = np.array([[0.0], [1.0], [10.0], [11.0]])
    s = silhueta_media(x, np.array([0, 0, 1, 1]))
    # a = 1 para todos; b = distância média ao outro grupo: 10,5 / 9,5 / 9,5 / 10,5
    assert s == pytest.approx(np.mean([1 - 1 / 10.5, 1 - 1 / 9.5, 1 - 1 / 9.5, 1 - 1 / 10.5]))


def test_escolher_k_respeita_faixa_e_pontos_distintos():
    rng = np.random.default_rng(4)
    x = rng.normal(size=(17, 2))
    for criterio in ("silhueta", "gap", "inercia"):
        k, info = escolher_k(x, np.ones(17), 3, 5, criterio, gerador=np.random.default_rng(1))
        assert 3 <= k <= 5
        assert info["criterio"] == criterio
    poucos = np.array([[0.0, 0], [0, 0], [1, 1], [1, 1], [2, 2]])
    assert escolher_k(poucos, np.ones(5), 3, 5)[0] == 3
    with pytest.raises(ValueError):
        escolher_k(x, np.ones(17), criterio="outro")


def test_k_por_inercia_encontra_grupos_obvios():
    centros = [(0, 0), (10, 0), (0, 10), (10, 10)]
    x = np.vstack([np.array(c) + np.random.default_rng(i).normal(0, 0.2, (4, 2))
                   for i, c in enumerate(centros)])  # fmt: skip
    assert k_por_inercia(ward_ponderado(x, np.ones(16)), 3, 6) == 4


# --- Rotulagem ----------------------------------------------------------------


def test_classificacao_de_padrao_concentrado():
    c = classificar(pd.Series(resposta_padrao(), index=METAS))
    r = c.rotulos["rotulo"]
    assert r[7] == ALTA
    assert r[9] == MEDIA
    assert r[12] == BAIXA and r[13] == BAIXA
    assert (r.drop([7, 9, 12, 13]) == NAO_ADERENTE).all()
    assert 3 <= c.k <= 5
    assert set(c.rotulos["regra"]) <= {
        "categoria_do_grupo", "desempate_frequencia", "centroide_mais_proximo",
    }  # fmt: skip
    assert c.alertas == []


def test_classificacao_uma_dimensao():
    resp = resposta_padrao(ods_alta=(), ods_media=(), ods_baixa=(6, 15))
    c = classificar(pd.Series(resp, index=METAS))
    assert c.ca.n_dimensoes == 1
    assert c.k is None
    r = c.rotulos["rotulo"]
    assert r[6] == BAIXA and r[15] == BAIXA
    assert (r.drop([6, 15]) == NAO_ADERENTE).all()
    assert set(c.rotulos["regra"]) == {"uma_dimensao"}


def test_escore_ordinal_e_alerta():
    resp = resposta_padrao()
    c = classificar(pd.Series(resp, index=METAS))
    assert c.rotulos.loc[7, "escore_medio"] == 3
    assert c.rotulos.loc[7, "escore_maximo"] == 3
    assert c.rotulos.loc[1, "escore_maximo"] == 0


def test_classificacao_reprodutivel():
    s = pd.Series(resposta_padrao(), index=METAS)
    p = Parametros(criterio_k="gap", gap_referencias=10)
    a, b = classificar(s, p), classificar(s, p)
    pd.testing.assert_frame_equal(a.rotulos, b.rotulos)


def test_autovalores_empatados_usam_todas_as_dimensoes():
    from ods_core.classificacao import dimensoes_para_clusterizar

    assert dimensoes_para_clusterizar(np.array([0.5, 0.2, 0.1]), 2) == 2
    assert dimensoes_para_clusterizar(np.array([1.0, 1.0, 1.0]), 2) == 3
    assert dimensoes_para_clusterizar(np.array([0.5, 0.2, 0.2]), 2) == 3
    c = classificar(pd.Series(resposta_padrao(), index=METAS))  # associação perfeita
    assert c.dimensoes_clusterizacao == 3
    assert c.ca.n_dimensoes == 2  # o mapa perceptual continua em 2D


def test_independente_de_rotacao_no_autoespaco():
    """Simula outra biblioteca numérica: girar as coordenadas não muda os rótulos."""
    from ods_core.clusterizacao import particionar

    s = pd.Series(resposta_padrao(), index=METAS)
    c = classificar(s)
    x = c.ca.linhas.to_numpy()
    base = anacor(preparar_tabela(c.contagens, True), 3).linhas.to_numpy()
    ang = 0.7
    rot = np.array([[1, 0, 0], [0, np.cos(ang), -np.sin(ang)], [0, np.sin(ang), np.cos(ang)]])
    g1, _, _ = particionar(np.round(base, 10), c.pesos, c.k)
    g2, _, _ = particionar(np.round(base @ rot, 10), c.pesos, c.k)
    # mesma partição (a numeração pode mudar com a rotação)
    pares = {(a, b) for a, b in zip(g1, g2, strict=True)}
    assert len(pares) == len(set(g1))
    assert x.shape[1] == 2
