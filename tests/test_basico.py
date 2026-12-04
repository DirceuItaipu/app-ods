"""Teste mínimo: confirma que o pacote é importável e a linha de comando responde."""

import ods_core
from ods_core.cli import main


def test_versao_definida():
    assert ods_core.__version__


def test_cli_executa(capsys):
    assert main([]) == 0
    assert "App ODS" in capsys.readouterr().out
