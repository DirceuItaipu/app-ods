"""Validação e limpeza automática das respostas, com log (§6.3).

Ordem das regras:

1. domínio das respostas (normaliza; irreconhecível → pendência);
2. código do programa (correção informada pelo administrador; inválido → pendência);
3. nome do gestor (padroniza pelo cadastro);
4. vários envios do mesmo gestor para o mesmo programa → vale o mais recente;
5. resposta 100% "Não se Aplica" → descarte com alerta;
6. resposta sem nenhum "Não se Aplica" → alerta, sem bloqueio;
7. orçamento informado ≠ oficial → alerta; usa o oficial.

A regra 4 vem antes da 5 porque "vale sempre o envio mais recente": se o último
envio for 100% "Não se Aplica", é ele que conta.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ods_core.cadastro import Cadastro
from ods_core.constantes import NAO_SE_APLICA, chave_texto, formatar_nome, normalizar_categoria
from ods_core.leitura import Coleta
from ods_core.ocorrencias import Ocorrencia
from ods_core.parametros import Parametros

ETAPA = "limpeza"


def moeda(valor: float) -> str:
    """1234567.8 → '1.234.567,80' (formato brasileiro)."""
    return f"{valor:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")


VALIDA = "valida"
PENDENTE = "pendente"
DESCARTADA = "descartada"


@dataclass
class ResultadoLimpeza:
    """``respostas`` ganha as colunas ``codigo``, ``gestor_padrao``, ``gestor_chave``,
    ``orcamento_usado`` e ``situacao`` (valida / pendente / descartada).
    ``itens`` traz as respostas já normalizadas (``None`` onde irreconhecível)."""

    respostas: pd.DataFrame
    itens: pd.DataFrame
    ocorrencias: list[Ocorrencia] = field(default_factory=list)

    @property
    def ids_validos(self) -> list[str]:
        return list(self.respostas.index[self.respostas["situacao"] == VALIDA])


def limpar(
    coleta: Coleta,
    cadastro: Cadastro | None = None,
    parametros: Parametros | None = None,
    correcoes_programa: dict[str, str] | None = None,
) -> ResultadoLimpeza:
    """Aplica as regras da §6.3.

    ``correcoes_programa`` mapeia o texto do programa como veio no arquivo para o
    código correto — é como o administrador resolve a pendência de código inválido.
    """
    cadastro = cadastro or Cadastro()
    parametros = parametros or Parametros()
    correcoes = {chave_texto(k): v for k, v in (correcoes_programa or {}).items()}
    log: list[Ocorrencia] = []

    resp = coleta.respostas.copy()
    resp["codigo"] = resp["programa_codigo"].astype(object)
    resp["situacao"] = VALIDA

    def registrar(rid: str, regra: str, tipo: str, detalhe: str) -> None:
        codigo = resp.at[rid, "codigo"]
        log.append(
            Ocorrencia(ETAPA, regra, tipo, detalhe, rid, None if pd.isna(codigo) else codigo)
        )

    # 1. Domínio das respostas -------------------------------------------------
    itens = coleta.itens.map(normalizar_categoria).astype(object)
    for rid in resp.index:
        originais = coleta.itens.loc[rid]
        normais = itens.loc[rid]
        irreconheciveis = [m for m in itens.columns if normais[m] is None]
        alterados = [
            m for m in itens.columns if normais[m] is not None and originais[m] != normais[m]
        ]
        if alterados:
            registrar(rid, "dominio", "normalizacao", f"{len(alterados)} valor(es) padronizado(s)")
        if irreconheciveis:
            exemplos = ", ".join(irreconheciveis[:5]) + ("…" if len(irreconheciveis) > 5 else "")
            registrar(
                rid,
                "dominio",
                "pendencia",
                f"{len(irreconheciveis)} resposta(s) irreconhecível(is) ou vazia(s): {exemplos}",
            )
            resp.at[rid, "situacao"] = PENDENTE

    # 2. Código do programa ----------------------------------------------------
    padrao = re.compile(parametros.padrao_codigo_programa)
    for rid in resp.index:
        corrigido = correcoes.get(chave_texto(resp.at[rid, "programa_bruto"]))
        if corrigido:
            original = resp.at[rid, "codigo"]
            resp.at[rid, "codigo"] = corrigido
            registrar(rid, "codigo", "normalizacao", f"código corrigido ({original} → {corrigido})")
        codigo = resp.at[rid, "codigo"]
        if cadastro.codigos_validos is not None:
            valido = codigo in cadastro.codigos_validos
        else:
            valido = isinstance(codigo, str) and bool(padrao.match(codigo))
        if not valido:
            registrar(rid, "codigo", "pendencia", "programa sem código válido")
            resp.at[rid, "situacao"] = PENDENTE

    # 3. Nome do gestor --------------------------------------------------------
    padroes = {chave_texto(n): n for n in cadastro.gestores}
    resp["gestor_chave"] = resp["gestor"].map(chave_texto)
    resp["gestor_padrao"] = resp["gestor"].map(formatar_nome).astype(object)
    for rid in resp.index:
        chave = resp.at[rid, "gestor_chave"]
        if padroes:
            if chave in padroes:
                resp.at[rid, "gestor_padrao"] = padroes[chave]
            else:
                registrar(rid, "gestor", "alerta", "gestor não encontrado no cadastro")
        if resp.at[rid, "gestor_padrao"] != resp.at[rid, "gestor"]:
            registrar(rid, "gestor", "normalizacao", "grafia do nome padronizada")

    # 4. Vários envios do mesmo gestor para o mesmo programa ------------------
    candidatos = resp[resp["situacao"] == VALIDA]
    ordem = candidatos.assign(_ordem=range(len(candidatos))).sort_values(["enviado_em", "_ordem"])
    for (_codigo, _gestor), grupo in ordem.groupby(["codigo", "gestor_chave"], sort=False):
        if len(grupo) < 2:
            continue
        mais_recente = grupo.index[-1]
        for rid in grupo.index[:-1]:
            registrar(
                rid,
                "envio_duplicado",
                "descarte",
                f"substituído por envio mais recente do mesmo gestor ({mais_recente})",
            )
            resp.at[rid, "situacao"] = DESCARTADA

    # 5 e 6. Proporção de "Não se Aplica" -------------------------------------
    for rid in resp.index[resp["situacao"] == VALIDA]:
        linha = itens.loc[rid]
        if (linha == NAO_SE_APLICA).all():
            registrar(rid, "todas_nao_se_aplica", "descarte", 'resposta 100% "Não se Aplica"')
            resp.at[rid, "situacao"] = DESCARTADA
        elif not (linha == NAO_SE_APLICA).any():
            registrar(rid, "nenhuma_nao_se_aplica", "alerta", 'nenhuma meta "Não se Aplica"')

    # 7. Orçamento -------------------------------------------------------------
    resp["orcamento_usado"] = resp["orcamento"].astype(float)
    for rid in resp.index:
        codigo = resp.at[rid, "codigo"]
        informado = resp.at[rid, "orcamento"]
        oficial = cadastro.orcamento_oficial.get(codigo) if isinstance(codigo, str) else None
        if oficial is not None:
            # Sem valor informado (ex.: coleta pelo app) usa-se o oficial sem alerta.
            if not pd.isna(informado) and not np.isclose(informado, oficial, rtol=0, atol=0.005):
                registrar(
                    rid,
                    "orcamento",
                    "alerta",
                    f"orçamento informado ({moeda(informado)}) ≠ oficial ({moeda(oficial)}); "
                    "usado o oficial",
                )
            resp.at[rid, "orcamento_usado"] = float(oficial)
        elif pd.isna(informado) or informado <= 0:
            registrar(rid, "orcamento", "alerta", "orçamento ausente ou zero, sem valor oficial")

    return ResultadoLimpeza(respostas=resp, itens=itens, ocorrencias=log)
