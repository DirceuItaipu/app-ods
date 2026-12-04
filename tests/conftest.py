"""Construtores de dados fictícios para os testes (nenhum dado real)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import pytest

from ods_core.constantes import ALTA, BAIXA, MEDIA, NAO_SE_APLICA
from ods_core.leitura import Coleta
from ods_core.metas import METAS_POR_ODS


def todas_as_metas() -> list[str]:
    metas = []
    for ods, n in METAS_POR_ODS.items():
        numericas = {1: 5, 2: 5, 3: 9, 4: 7, 5: 6, 6: 6, 7: 3, 8: 10, 9: 5, 10: 7,
                     11: 7, 12: 8, 13: 3, 14: 7, 15: 9, 16: 10, 17: 19}[ods]  # fmt: skip
        metas += [f"{ods}.{i}" for i in range(1, numericas + 1)]
        metas += [f"{ods}.{letra}" for letra in "abcd"[: n - numericas]]
    return metas


METAS = todas_as_metas()


def resposta_padrao(ods_alta=(7,), ods_media=(9,), ods_baixa=(12, 13)) -> dict[str, str]:
    """Resposta concentrada em poucos ODS (padrão significativo)."""
    r = {}
    for m in METAS:
        ods = int(m.split(".")[0])
        if ods in ods_alta:
            r[m] = ALTA
        elif ods in ods_media:
            r[m] = MEDIA
        elif ods in ods_baixa:
            r[m] = BAIXA
        else:
            r[m] = NAO_SE_APLICA
    return r


def montar_coleta(envios: list[dict]) -> Coleta:
    """Cada envio: ``programa`` (texto), ``gestor``, ``itens`` (meta→valor) e,
    opcionalmente, ``orcamento`` e ``minutos`` (ordem de envio)."""
    base = datetime(2024, 6, 1, 12, 0)
    ids = [str(1000 + i) for i in range(len(envios))]
    linhas = []
    for e in envios:
        texto = e["programa"]
        codigo, nome = (texto.split(":", 1) + [""])[:2] if ":" in texto else (None, texto)
        linhas.append(
            {
                "area": "XXXX.XX",
                "programa_codigo": codigo.strip() if codigo else None,
                "programa_nome": nome.strip(),
                "programa_bruto": texto,
                "orcamento": float(e.get("orcamento", 1000.0)),
                "gestor": e["gestor"],
                "enviado_em": base + timedelta(minutes=e.get("minutos", 0)),
            }
        )
    respostas = pd.DataFrame(linhas, index=pd.Index(ids, name="resposta_id"))
    itens = pd.DataFrame([e["itens"] for e in envios], index=respostas.index, columns=METAS)
    return Coleta(respostas=respostas, itens=itens.astype(object))


@pytest.fixture
def coleta_simples() -> Coleta:
    return montar_coleta(
        [{"programa": "000000001 : Programa A", "gestor": "Ana Souza", "itens": resposta_padrao()}]
    )
