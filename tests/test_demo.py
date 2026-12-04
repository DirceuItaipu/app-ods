"""Regressão sobre os dados de demonstração anonimizados (públicos: roda também no CI)."""

from pathlib import Path

import pytest

from ods_core.banco.agregacao import tabela_niveis
from ods_core.banco.demo import ARQUIVO_PADRAO, carregar_demo
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.leitura import ler_export_cognito
from ods_core.pipeline import processar

pytestmark = pytest.mark.skipif(not Path(ARQUIVO_PADRAO).exists(), reason="demo/ ausente")


def test_demo_reproduz_a_estatistica_do_ciclo_real():
    """As respostas são as reais de 2024 (DC + RS): mesmos números do processamento real."""
    r = processar(ler_export_cognito(ARQUIVO_PADRAO))
    assert r.limpeza.respostas["situacao"].value_counts().to_dict() == {
        "valida": 111,
        "pendente": 5,
        "descartada": 3,
    }
    assert r.programas["situacao"].value_counts().to_dict() == {
        "incluido": 71,
        "excluido_nao_significativo": 21,
        "pendente": 9,
    }
    assert r.rotulos["rotulo"].value_counts().to_dict() == {
        "Não aderente": 844,
        "Baixa": 170,
        "Média": 124,
        "Alta": 69,
    }


def test_carregar_demo_no_banco(tmp_path):
    motor = criar_motor(f"sqlite:///{tmp_path / 'demo.db'}")
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        proc = carregar_demo(s)
        niveis = tabela_niveis(s, proc)
        assert set(niveis["nivel"]) == {"Organização", "Diretoria", "Área"}
        with pytest.raises(ValueError, match="já existe"):
            carregar_demo(s)
