import numpy as np
import pytest
from conftest import METAS, montar_coleta, resposta_padrao

from ods_core.cadastro import Cadastro
from ods_core.concordancia import (
    EXCECAO,
    GESTOR_EFETIVO,
    PENDENCIA_GESTOR_EFETIVO,
    PENDENCIA_REENVIO,
    UNICO,
    avaliar_concordancia,
    concordancia_absoluta,
    contagens_por_item,
    gwet_ac1,
    kappa_cohen,
    kappa_fleiss,
    kappa_ponderado,
)
from ods_core.constantes import ALTA, BAIXA, MEDIA, NAO_SE_APLICA
from ods_core.limpeza import limpar

# --- Métricas ----------------------------------------------------------------


def test_concordancia_absoluta():
    assert concordancia_absoluta(["A", "B", "C", "D"], ["A", "B", "X", "D"]) == 0.75


def test_kappa_cohen_exemplo_classico():
    # Tabela 2×2 [[20, 5], [10, 15]]: po = 0,70; pe = 0,50 → κ = 0,40
    a = [ALTA] * 25 + [BAIXA] * 25
    b = [ALTA] * 20 + [BAIXA] * 5 + [ALTA] * 10 + [BAIXA] * 15
    assert kappa_cohen(a, b) == pytest.approx(0.40)


def test_kappa_ponderado_penaliza_menos_discordancia_vizinha():
    a = [ALTA, MEDIA, BAIXA, NAO_SE_APLICA] * 5
    vizinha = [MEDIA, MEDIA, BAIXA, NAO_SE_APLICA] * 5  # Alta → Média
    distante = [NAO_SE_APLICA, MEDIA, BAIXA, NAO_SE_APLICA] * 5  # Alta → NA
    assert kappa_ponderado(a, vizinha) > kappa_ponderado(a, distante)
    assert kappa_ponderado(a, a) == pytest.approx(1.0)


def test_kappa_fleiss_exemplo_da_literatura():
    # Fleiss (1971), exemplo clássico: 10 itens, 14 avaliadores, 5 categorias → κ ≈ 0,210
    contagens = [
        [0, 0, 0, 0, 14], [0, 2, 6, 4, 2], [0, 0, 3, 5, 6], [0, 3, 9, 2, 0], [2, 2, 8, 1, 1],
        [7, 7, 0, 0, 0], [3, 2, 6, 3, 0], [2, 5, 3, 2, 2], [6, 5, 2, 1, 0], [0, 2, 2, 3, 7],
    ]  # fmt: skip
    assert kappa_fleiss(contagens) == pytest.approx(0.210, abs=0.001)


def test_gwet_ac1_dois_avaliadores():
    a = [ALTA] * 25 + [BAIXA] * 25
    b = [ALTA] * 20 + [BAIXA] * 5 + [ALTA] * 10 + [BAIXA] * 15
    # pa = 0,70. π = proporção de cada categoria somando os dois avaliadores:
    # Alta = (25 + 30) / 100 = 0,55; Baixa = 0,45. pe = Σ π(1−π) / (q−1), com q = 4.
    pi = np.array([0.55, 0.0, 0.45, 0.0])
    pe = (pi * (1 - pi)).sum() / 3
    esperado = (0.70 - pe) / (1 - pe)
    m = contagens_por_item([a, b], categorias=(ALTA, MEDIA, BAIXA, NAO_SE_APLICA))
    assert gwet_ac1(m) == pytest.approx(esperado)


def test_concordancia_perfeita():
    a = [ALTA, BAIXA, NAO_SE_APLICA, MEDIA] * 10
    m = contagens_por_item([a, a, a])
    assert kappa_fleiss(m) == pytest.approx(1.0)
    assert gwet_ac1(m) == pytest.approx(1.0)


# --- Decisão por programa ------------------------------------------------------


def _alterar(itens: dict, n: int) -> dict:
    """Troca a resposta de ``n`` metas (Não se Aplica ↔ Baixa)."""
    novo = dict(itens)
    for m in METAS[:n]:
        novo[m] = BAIXA if novo[m] == NAO_SE_APLICA else NAO_SE_APLICA
    return novo


def _coleta(*conjuntos_itens, gestores=None):
    gestores = gestores or ["Ana", "Beto", "Caio"]
    return montar_coleta(
        [
            {"programa": "000000001 : P", "gestor": g, "itens": it}
            for g, it in zip(gestores, conjuntos_itens, strict=False)
        ]
    )


def test_programa_com_um_respondente():
    r = avaliar_concordancia(limpar(_coleta(resposta_padrao())))
    assert r.programas.loc["000000001", "decisao"] == UNICO
    assert r.programas.loc["000000001", "resposta_escolhida"] == "1000"


def test_dois_respondentes_acima_do_corte_usa_gestor_efetivo():
    base = resposta_padrao()
    coleta = _coleta(base, _alterar(base, 20))  # 149/169 = 88% de concordância
    cad = Cadastro(gestor_efetivo={"000000001": "Beto"})
    r = avaliar_concordancia(limpar(coleta), cad)
    prog = r.programas.loc["000000001"]
    assert prog["decisao"] == GESTOR_EFETIVO
    assert prog["resposta_escolhida"] == "1001"
    assert prog["menor_concordancia"] == pytest.approx(149 / 169)


def test_sem_gestor_efetivo_cadastrado_vira_pendencia():
    base = resposta_padrao()
    r = avaliar_concordancia(limpar(_coleta(base, base)))
    assert r.programas.loc["000000001", "decisao"] == PENDENCIA_GESTOR_EFETIVO
    assert any(o.regra == "gestor_efetivo" and o.tipo == "pendencia" for o in r.ocorrencias)


def test_abaixo_do_corte_vira_pendencia_de_reenvio():
    base = resposta_padrao()
    coleta = _coleta(base, _alterar(base, 40))  # 129/169 = 76%
    cad = Cadastro(gestor_efetivo={"000000001": "Ana"})
    r = avaliar_concordancia(limpar(coleta), cad)
    assert r.programas.loc["000000001", "decisao"] == PENDENCIA_REENVIO
    assert r.programas.loc["000000001", "resposta_escolhida"] is None


def test_corte_exato_e_aceito():
    base = resposta_padrao()
    # 80% de 169 não é inteiro; com corte = 135/169 a concordância fica exatamente no corte
    from ods_core.parametros import Parametros

    coleta = _coleta(base, _alterar(base, 34))  # 135/169
    cad = Cadastro(gestor_efetivo={"000000001": "Ana"})
    r = avaliar_concordancia(limpar(coleta), cad, Parametros(corte_concordancia=135 / 169))
    assert r.programas.loc["000000001", "decisao"] == GESTOR_EFETIVO


def test_tres_respondentes_um_par_abaixo_bloqueia():
    base = resposta_padrao()
    # Ana×Beto 100%, Ana×Caio 88%, Beto×Caio 88% → ok; depois Caio mais distante → pendência
    cad = Cadastro(gestor_efetivo={"000000001": "Ana"})
    ok = avaliar_concordancia(limpar(_coleta(base, base, _alterar(base, 20))), cad)
    assert ok.programas.loc["000000001", "decisao"] == GESTOR_EFETIVO
    assert len(ok.pares) == 3
    assert not np.isnan(ok.programas.loc["000000001", "kappa_fleiss"])

    ruim = avaliar_concordancia(limpar(_coleta(base, base, _alterar(base, 40))), cad)
    assert ruim.programas.loc["000000001", "decisao"] == PENDENCIA_REENVIO


def test_excecao_exige_justificativa_e_segue_com_gestor_efetivo():
    base = resposta_padrao()
    coleta = _coleta(base, _alterar(base, 40))
    cad = Cadastro(gestor_efetivo={"000000001": "Ana"})
    with pytest.raises(ValueError, match="justificativa"):
        avaliar_concordancia(limpar(coleta), cad, excecoes={"000000001": "  "})
    r = avaliar_concordancia(
        limpar(coleta), cad, excecoes={"000000001": "Gestores confirmaram por reunião"}
    )
    assert r.programas.loc["000000001", "decisao"] == EXCECAO
    assert r.programas.loc["000000001", "resposta_escolhida"] == "1000"
    assert any(o.regra == "excecao" and o.tipo == "informacao" for o in r.ocorrencias)
