from conftest import METAS, montar_coleta, resposta_padrao

from ods_core.cadastro import Cadastro
from ods_core.constantes import ALTA, BAIXA, NAO_SE_APLICA
from ods_core.limpeza import DESCARTADA, PENDENTE, VALIDA, limpar


def _regras(resultado, tipo=None):
    return [(o.resposta_id, o.regra) for o in resultado.ocorrencias if tipo in (None, o.tipo)]


def test_resposta_valida_sem_ocorrencias(coleta_simples):
    r = limpar(coleta_simples)
    assert r.ids_validos == ["1000"]
    assert _regras(r) == []


def test_normaliza_dominio():
    itens = resposta_padrao()
    itens[METAS[0]] = " alta"
    itens[METAS[1]] = "BAIXA "
    r = limpar(montar_coleta([{"programa": "000000001 : P", "gestor": "Ana", "itens": itens}]))
    assert r.itens.loc["1000", METAS[0]] == ALTA
    assert r.itens.loc["1000", METAS[1]] == BAIXA
    assert ("1000", "dominio") in _regras(r, "normalizacao")
    assert r.ids_validos == ["1000"]


def test_valor_irreconhecivel_vira_pendencia():
    itens = resposta_padrao()
    itens[METAS[5]] = "talvez"
    r = limpar(montar_coleta([{"programa": "000000001 : P", "gestor": "Ana", "itens": itens}]))
    assert r.respostas.loc["1000", "situacao"] == PENDENTE
    assert ("1000", "dominio") in _regras(r, "pendencia")


def test_codigo_invalido_vira_pendencia_e_correcao_resolve():
    envio = {"programa": "01234 : Programa truncado", "gestor": "Ana", "itens": resposta_padrao()}
    r = limpar(montar_coleta([envio]))
    assert r.respostas.loc["1000", "situacao"] == PENDENTE
    assert ("1000", "codigo") in _regras(r, "pendencia")

    r2 = limpar(
        montar_coleta([envio]), correcoes_programa={"01234 : Programa truncado": "000001234"}
    )
    assert r2.respostas.loc["1000", "codigo"] == "000001234"
    assert r2.ids_validos == ["1000"]


def test_codigo_fora_do_cadastro():
    envio = {"programa": "000000009 : P", "gestor": "Ana", "itens": resposta_padrao()}
    r = limpar(montar_coleta([envio]), Cadastro(codigos_validos={"000000001"}))
    assert r.respostas.loc["1000", "situacao"] == PENDENTE


def test_envio_duplicado_vale_o_mais_recente():
    coleta = montar_coleta(
        [
            {
                "programa": "000000001 : P",
                "gestor": "ANA SOUZA",
                "itens": resposta_padrao(),
                "minutos": 10,
            },
            {
                "programa": "000000001 : P",
                "gestor": "Ana  Souza",
                "itens": resposta_padrao(),
                "minutos": 5,
            },
        ]  # fmt: skip
    )
    r = limpar(coleta)
    assert r.respostas.loc["1000", "situacao"] == VALIDA  # enviado depois
    assert r.respostas.loc["1001", "situacao"] == DESCARTADA
    assert ("1001", "envio_duplicado") in _regras(r, "descarte")


def test_duplicado_mais_recente_100_nao_se_aplica_descarta_programa():
    todas_na = {m: NAO_SE_APLICA for m in METAS}
    coleta = montar_coleta(
        [
            {
                "programa": "000000001 : P",
                "gestor": "Ana",
                "itens": resposta_padrao(),
                "minutos": 0,
            },
            {"programa": "000000001 : P", "gestor": "Ana", "itens": todas_na, "minutos": 9},
        ]  # fmt: skip
    )
    r = limpar(coleta)
    assert r.ids_validos == []
    assert ("1000", "envio_duplicado") in _regras(r, "descarte")
    assert ("1001", "todas_nao_se_aplica") in _regras(r, "descarte")


def test_gestores_diferentes_nao_sao_duplicados():
    coleta = montar_coleta(
        [
            {"programa": "000000001 : P", "gestor": "Ana", "itens": resposta_padrao()},
            {"programa": "000000001 : P", "gestor": "Beto", "itens": resposta_padrao()},
        ]
    )
    assert limpar(coleta).ids_validos == ["1000", "1001"]


def test_sem_nenhum_nao_se_aplica_gera_alerta_sem_bloquear():
    itens = {m: (ALTA if i % 2 else BAIXA) for i, m in enumerate(METAS)}
    r = limpar(montar_coleta([{"programa": "000000001 : P", "gestor": "Ana", "itens": itens}]))
    assert r.ids_validos == ["1000"]
    assert ("1000", "nenhuma_nao_se_aplica") in _regras(r, "alerta")


def test_nome_padronizado_pelo_cadastro():
    cad = Cadastro(gestores=["Ana Maria de Souza"])
    coleta = montar_coleta(
        [{"programa": "000000001 : P", "gestor": "ANA MARIA DE SOUZA", "itens": resposta_padrao()}]
    )
    r = limpar(coleta, cad)
    assert r.respostas.loc["1000", "gestor_padrao"] == "Ana Maria de Souza"


def test_gestor_fora_do_cadastro_gera_alerta():
    cad = Cadastro(gestores=["Ana Souza"])
    coleta = montar_coleta(
        [{"programa": "000000001 : P", "gestor": "Ana Sousa", "itens": resposta_padrao()}]
    )
    assert ("1000", "gestor") in _regras(limpar(coleta, cad), "alerta")


def test_orcamento_oficial_prevalece():
    cad = Cadastro(orcamento_oficial={"000000001": 5000.0})
    coleta = montar_coleta(
        [
            {
                "programa": "000000001 : P",
                "gestor": "Ana",
                "itens": resposta_padrao(),
                "orcamento": 10_000_000,
            }
        ]  # fmt: skip
    )
    r = limpar(coleta, cad)
    assert r.respostas.loc["1000", "orcamento_usado"] == 5000.0
    assert ("1000", "orcamento") in _regras(r, "alerta")


def test_orcamento_zero_sem_oficial_gera_alerta():
    coleta = montar_coleta(
        [{"programa": "000000001 : P", "gestor": "Ana", "itens": resposta_padrao(), "orcamento": 0}]
    )
    assert ("1000", "orcamento") in _regras(limpar(coleta), "alerta")


def test_sem_orcamento_informado_usa_oficial_sem_alerta():
    cad = Cadastro(orcamento_oficial={"000000001": 5000.0})
    coleta = montar_coleta(
        [
            {
                "programa": "000000001 : P",
                "gestor": "Ana",
                "itens": resposta_padrao(),
                "orcamento": float("nan"),
            }
        ]
    )
    r = limpar(coleta, cad)
    assert r.respostas.loc["1000", "orcamento_usado"] == 5000.0
    assert ("1000", "orcamento") not in _regras(r, "alerta")


def test_formato_de_moeda_brasileiro():
    from ods_core.limpeza import moeda

    assert moeda(1234567.8) == "1.234.567,80"
