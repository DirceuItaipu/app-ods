"""Gera os dados de demonstração anonimizados (§10) a partir dos exports reais.

Uso (no computador do mantenedor, onde estão os dados reais):
    python scripts/gerar_demo_anonimizado.py --saida demo \\
        --respostas dados_privados/EXPORT_DC.xlsx dados_privados/EXPORT_RS.xlsx:2024

Mantém: as respostas meta a meta (comportamento estatístico), a estrutura de
duplicidades, multirrespondentes e códigos inválidos (para exercitar a limpeza).
Substitui: códigos e nomes de programas, nomes de gestores, siglas de área e
diretoria, orçamentos (valores sintéticos) e datas de envio. Embaralha as linhas.

A tabela de correspondência real → fictício é gravada em ``dados_privados/`` (fora
do Git) e NUNCA na pasta de saída.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ods_core.constantes import chave_texto  # noqa: E402
from ods_core.leitura import separar_programa  # noqa: E402
from ods_core.metas import codigo_meta_da_coluna  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--respostas", nargs="+", required=True)
    ap.add_argument("--saida", type=Path, default=Path("demo"))
    ap.add_argument("--semente", type=int, default=20261204)
    args = ap.parse_args()
    rng = np.random.default_rng(args.semente)

    partes = []
    for item in args.respostas:
        caminho, _, filtro = (
            item.rpartition(":") if item.rsplit(":", 1)[-1].isdigit() else (item, "", "")
        )
        df = pd.read_excel(caminho or item, dtype=object)
        if filtro:
            df = df[pd.to_numeric(df["AnoDeExecução"], errors="coerce") == int(filtro)]
        df = df.drop(columns=[c for c in df.columns if c == "AnoDeExecução"])
        df = df.rename(columns={df.columns[0]: "Formulario_Id"})
        partes.append(df)
    bruto = pd.concat(partes, ignore_index=True)
    metas = [c for c in bruto.columns if codigo_meta_da_coluna(str(c))]

    # Correspondências estáveis (a mesma entidade real recebe sempre o mesmo fictício)
    def diretoria(area: str) -> str:
        return "RS" if str(area).split(".")[0] == "RS" else "DC"

    areas_reais = sorted(bruto["ÁreaGestora"].dropna().unique())
    dirs = {
        d: f"DIR-{chr(65 + i)}" for i, d in enumerate(sorted({diretoria(a) for a in areas_reais}))
    }
    areas = {
        a: f"ÁREA-{i:02d}.{dirs[diretoria(a)]}"
        for i, a in enumerate(rng.permutation(areas_reais), start=1)
    }
    gestores_reais = sorted({chave_texto(g) for g in bruto["Gestor"].dropna()})
    gestores = {
        g: f"Gestor {i:03d}" for i, g in enumerate(rng.permutation(gestores_reais), start=1)
    }

    programas: dict[str, tuple[str, str]] = {}
    for texto in bruto["ProgramaAção"]:
        codigo, nome = separar_programa(texto)
        chave = codigo if codigo else chave_texto(nome)
        if chave in programas:
            continue
        n = len(programas) + 1
        if codigo and codigo.isdigit() and len(codigo) == 9:
            programas[chave] = (f"{900000000 + n:09d}", f"Programa Demonstração {n:03d}")
        elif codigo:  # código fora do padrão (truncado/contrato): mantém o "defeito"
            programas[chave] = (
                "9" * len(codigo) if len(codigo) < 9 else "9" * 10,
                f"Programa Demonstração {n:03d}",
            )
        else:  # sem código
            programas[chave] = ("", f"Programa Demonstração {n:03d} (sem código)")

    def programa_ficticio(texto: str) -> str:
        codigo, nome = separar_programa(texto)
        cod, nome_novo = programas[codigo if codigo else chave_texto(nome)]
        return f"{cod} : {nome_novo}" if cod else nome_novo

    orcamento = {k: round(float(rng.lognormal(12.5, 1.3)), 2) for k in programas}
    inicio = datetime(2024, 6, 3, 9, 0)
    saida = pd.DataFrame(
        {
            "Formulario_Id": range(1, len(bruto) + 1),
            "ÁreaGestora": bruto["ÁreaGestora"].map(areas),
            "ProgramaAção": bruto["ProgramaAção"].map(programa_ficticio),
            "OrçamentoExecutadoUSD": [
                orcamento[(separar_programa(t)[0] or chave_texto(separar_programa(t)[1]))]
                for t in bruto["ProgramaAção"]
            ],
            "Gestor": bruto["Gestor"].map(lambda g: gestores[chave_texto(g)]),
            **{m: bruto[m].to_numpy() for m in metas},
            "Entry_Status": "Submitted",
        }
    )
    # Datas sintéticas preservando a ordem relativa dos envios (vale o mais recente)
    ordem = pd.to_datetime(bruto["Entry_DateSubmitted"]).rank(method="first").astype(int)
    saida["Entry_DateCreated"] = [inicio + timedelta(hours=int(r) * 5) for r in ordem]
    saida["Entry_DateSubmitted"] = saida["Entry_DateCreated"]
    saida = saida.sample(frac=1, random_state=args.semente).reset_index(drop=True)
    saida["Formulario_Id"] = range(1, len(saida) + 1)

    args.saida.mkdir(parents=True, exist_ok=True)
    saida.to_excel(args.saida / "respostas_demo_cognito.xlsx", index=False)
    privado = Path("dados_privados") / "correspondencia_demo.xlsx"
    with pd.ExcelWriter(privado) as xl:
        pd.DataFrame(
            [(k, *v) for k, v in programas.items()], columns=["real", "codigo_demo", "nome_demo"]
        ).to_excel(xl, sheet_name="programas", index=False)
        pd.DataFrame(list(areas.items()), columns=["real", "demo"]).to_excel(
            xl, sheet_name="areas", index=False
        )
    print(
        f"{len(saida)} respostas, {len(programas)} programas, {len(gestores)} gestores, "
        f"{len(areas)} áreas → {args.saida}/respostas_demo_cognito.xlsx"
    )
    print(f"Correspondência real → fictício (privada): {privado}")


if __name__ == "__main__":
    main()
