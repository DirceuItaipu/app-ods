"""Paridade R × Python (§9.2) em tabelas fictícias parecidas com as reais.

Roda o FactoMineR via ``Rscript``; é pulado se o R ou o FactoMineR não estiverem
instalados (caso do CI).
"""

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ods_core.anacor import anacor, preparar_tabela
from ods_core.clusterizacao import particionar
from ods_core.metas import METAS_POR_ODS

RSCRIPT = shutil.which("Rscript")
SCRIPT = Path(__file__).parent / "r" / "paridade_hcpc.R"


def _tem_factominer() -> bool:
    if not RSCRIPT:
        return False
    r = subprocess.run(  # noqa: S603
        [RSCRIPT, "-e", "quit(status = !requireNamespace('FactoMineR', quietly = TRUE))"],
        capture_output=True,
        check=False,
    )
    return r.returncode == 0


pytestmark = [
    pytest.mark.r,
    pytest.mark.skipif(not _tem_factominer(), reason="R/FactoMineR não instalados"),
]

N_TABELAS = 120


@pytest.fixture(scope="module")
def saida_r(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("paridade")
    rng = np.random.default_rng(2024)
    metas = np.array(list(METAS_POR_ODS.values()))
    tabelas = {}
    for i in range(N_TABELAS):
        t = np.array([rng.multinomial(m, rng.dirichlet([0.4, 0.5, 0.8, 3.0])) for m in metas])
        df = pd.DataFrame(t, index=[str(o) for o in METAS_POR_ODS], columns=["A", "M", "B", "N"])
        nome = f"t{i:03d}"
        df.to_csv(pasta / f"{nome}.csv")
        tabelas[nome] = df
    subprocess.run([RSCRIPT, str(SCRIPT), str(pasta)], check=True, capture_output=True)  # noqa: S603
    resultados: dict[tuple[str, str], np.ndarray] = {}
    for linha in (pasta / "saida_r.txt").read_text().splitlines():
        nome, chave, valores = linha.split(";")
        resultados[(nome, chave)] = np.array(valores.split(), dtype=float)
    return tabelas, resultados


def test_anacor_igual_ao_factominer(saida_r):
    tabelas, r = saida_r
    comparadas = 0
    for nome, t in tabelas.items():
        if (nome, "eig") not in r:
            continue
        ca = anacor(preparar_tabela(t, False), 2)
        assert ca.autovalores == pytest.approx(r[(nome, "eig")], abs=1e-8)
        assert ca.linhas.to_numpy().ravel() == pytest.approx(r[(nome, "row")], abs=1e-8)
        assert ca.colunas.to_numpy().ravel() == pytest.approx(r[(nome, "col")], abs=1e-8)
        comparadas += 1
    assert comparadas > 100


def test_hcpc_igual_ao_factominer(saida_r):
    tabelas, r = saida_r
    comparadas = 0
    for nome, t in tabelas.items():
        tp = preparar_tabela(t, False)
        if tp.shape[1] < 3:
            continue
        ca = anacor(tp, 2)
        for k in (3, 4, 5):
            if (nome, f"k{k}") not in r:
                continue
            grupos, _, _ = particionar(ca.linhas.to_numpy(), tp.sum(axis=1).to_numpy(), k)
            assert list(grupos) == list(r[(nome, f"k{k}")].astype(int)), (nome, k)
            comparadas += 1
    assert comparadas > 300
