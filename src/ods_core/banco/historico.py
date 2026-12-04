"""Reprocessamento dos ciclos históricos com as regras padronizadas (§6.10).

Monta o ciclo a partir das tabelas publicadas na época (programas, áreas e diretorias,
no formato do Power BI: ``Area;Programa;Orçamento;Gestor;Ano;Objetivo 1…17``),
importa as respostas brutas do Cognito, processa e agrega com as regras atuais e
guarda o resultado publicado ao lado (``ResultadoHistorico``) para comparação.

Convenções (decisão M22):
* hierarquia: diretoria → áreas; a área "RS" publicada é a própria diretoria RS;
* código do programa: o publicado; sem código, um código interno ``H<ano><nº>``;
* gestor efetivo: o gestor publicado quando o programa tem uma única linha publicada;
  com várias linhas (um por gestor) fica indefinido — a regra padronizada deixa
  o programa pendente, exatamente a divergência registrada na §13;
* o ODS 18 não existia: os ciclos históricos têm 17 ODS ("não avaliado" no 18).
"""

from __future__ import annotations

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ods_core.banco.agregacao import rotulos_dos_programas, tabela_niveis
from ods_core.banco.auditoria import registrar
from ods_core.banco.cadastros import (
    adicionar_programa,
    adicionar_unidade,
    criar_ciclo,
    obter_ou_criar_usuario,
)
from ods_core.banco.modelos import Ciclo, Organizacao, Processamento, ResultadoHistorico, Unidade
from ods_core.constantes import chave_texto
from ods_core.leitura import separar_programa
from ods_core.parametros import Parametros

NORMALIZA = {
    "alta": "Alta",
    "media": "Média",
    "baixa": "Baixa",
    "nao aderente": "Não aderente",
    "nao se aplica": "Não aderente",
}
OBJETIVOS = [f"Objetivo {i}" for i in range(1, 18)]
DIRETORIA_PADRAO = "DC"


def ler_publicado(caminho) -> pd.DataFrame:
    """CSV do Power BI (separador ';', UTF-8 ou Latin-1)."""
    for codificacao in ("utf-8", "latin-1"):
        try:
            return pd.read_csv(caminho, sep=";", dtype=str, encoding=codificacao)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"não foi possível ler {caminho}")


def _rotulo(valor) -> str:
    return NORMALIZA[chave_texto(valor)]


DIRETORIAS_POR_PREFIXO = {"RS": "RS"}


def _diretoria_da_area(area: str) -> str:
    """'RS' e 'RS.GB' → RS (pelo prefixo da sigla); as demais áreas → DC."""
    return DIRETORIAS_POR_PREFIXO.get(area.split(".")[0], DIRETORIA_PADRAO)


def montar_ciclo_historico(
    s: Session,
    org: Organizacao,
    ano: int,
    programas_publicados: pd.DataFrame,
    usuario_id: int | None = None,
    coletas: list | None = None,
) -> Ciclo:
    """Cria o ciclo ``ano`` com a estrutura e o cadastro deduzidos do que foi publicado.

    ``coletas`` (respostas brutas): programas que responderam mas não foram publicados
    (ex.: excluídos por não significância) também entram no cadastro, com código, nome,
    área e orçamento informados na resposta — senão virariam "código inválido".
    """
    pub = programas_publicados[programas_publicados["Ano"] == str(ano)]
    if pub.empty:
        raise ValueError(f"nenhum programa publicado em {ano}")
    ciclo = criar_ciclo(s, org, ano, Parametros(), usuario_id=usuario_id)
    ciclo.parametros = {**ciclo.parametros, "historico": True}
    diretorias = {}
    for area in sorted(pub["Area"].unique()):
        d = _diretoria_da_area(area)
        if d not in diretorias:
            diretorias[d] = adicionar_unidade(s, ciclo, d, f"Diretoria {d}", "Diretoria")
    areas = {
        a: diretorias[a]
        if a in diretorias
        else adicionar_unidade(s, ciclo, a, a, "Área", _diretoria_da_area(a))
        for a in sorted(pub["Area"].unique())
    }
    linhas_por_codigo: dict[str, list[pd.Series]] = {}
    for n, (_, linha) in enumerate(pub.iterrows(), start=1):
        codigo, _ = separar_programa(linha["Programa"])
        codigo = codigo if codigo and codigo.isdigit() and len(codigo) == 9 else f"H{ano}{n:05d}"
        linhas_por_codigo.setdefault(codigo, []).append(linha)
    for codigo, linhas in linhas_por_codigo.items():
        primeira = linhas[0]
        gestores = [
            obter_ou_criar_usuario(s, org, str(lin["Gestor"]).strip())
            for lin in linhas
            if isinstance(lin["Gestor"], str) and lin["Gestor"].strip()
        ]
        efetivo = gestores[0] if len(linhas) == 1 and gestores else None
        _, nome = separar_programa(primeira["Programa"])
        try:
            orc = float(str(primeira["Orçamento"]).replace(",", "."))
        except ValueError:
            orc = None
        adicionar_programa(
            s, ciclo, codigo, nome[:300], areas[primeira["Area"]], efetivo, gestores, orc, ano
        )
    cadastrados = set(linhas_por_codigo)
    for coleta in coletas or []:
        for _, r in coleta.respostas.sort_values("enviado_em").iterrows():
            codigo = r["programa_codigo"]
            if not (isinstance(codigo, str) and codigo.isdigit() and len(codigo) == 9):
                continue
            if codigo in cadastrados:
                continue
            area = str(r["area"]) if isinstance(r["area"], str) and r["area"] else "SEM_AREA"
            if area.split(".")[0] in DIRETORIAS_POR_PREFIXO and area not in areas:
                # Ex.: 'RS.GB' no formulário da RS — publicado direto na diretoria RS.
                d = _diretoria_da_area(area)
                if d not in diretorias:
                    diretorias[d] = adicionar_unidade(s, ciclo, d, f"Diretoria {d}", "Diretoria")
                areas[area] = diretorias[d]
            if area not in areas:
                areas[area] = adicionar_unidade(
                    s, ciclo, area, area, "Área", _diretoria_da_area(area)
                )
            gestor = obter_ou_criar_usuario(s, org, str(r["gestor"]).strip())
            orc = None if pd.isna(r["orcamento"]) else float(r["orcamento"])
            adicionar_programa(
                s, ciclo, codigo, str(r["programa_nome"])[:300], areas[area], gestor, [], orc, ano
            )
            cadastrados.add(codigo)
    registrar(
        s,
        "montar_ciclo_historico",
        "ciclo",
        ciclo.id,
        usuario_id,
        ano=ano,
        programas=len(cadastrados),
    )
    return ciclo


def correcoes_por_nome(s: Session, ciclo: Ciclo, textos: list[str]) -> dict[str, str]:
    """Respostas sem código válido → código do programa cadastrado de mesmo nome (ou prefixo)."""
    programas = {chave_texto(p.nome): p.codigo for p in ciclo.programas}
    correcoes = {}
    for texto in textos:
        codigo, nome = separar_programa(texto)
        if codigo and codigo.isdigit() and len(codigo) == 9:
            continue
        alvo = chave_texto(nome)
        achado = next(
            (
                c
                for n, c in programas.items()
                if n and (alvo.startswith(n[:25]) or n.startswith(alvo[:25]))
            ),
            None,
        )
        if achado:
            correcoes[texto] = achado
    return correcoes


def guardar_publicado(
    s: Session,
    ciclo: Ciclo,
    programas: pd.DataFrame,
    areas: pd.DataFrame | None = None,
    diretorias: pd.DataFrame | None = None,
    fonte: str = "tabelas publicadas (Power BI)",
) -> int:
    """Grava os rótulos publicados na época (programas, áreas e diretorias) do ciclo."""
    s.execute(delete(ResultadoHistorico).where(ResultadoHistorico.ciclo_id == ciclo.id))
    codigos = {chave_texto(p.nome): p.codigo for p in ciclo.programas}
    n = 0

    def gravar(nivel: str, tabela: pd.DataFrame, coluna: str) -> None:
        nonlocal n
        contagem: dict[str, int] = {}
        for _, linha in tabela[tabela["Ano"] == str(ciclo.ano)].iterrows():
            if nivel == "programa":
                codigo, nome = separar_programa(linha[coluna])
                entidade = (
                    codigo
                    if codigo and codigo.isdigit() and len(codigo) == 9
                    else codigos.get(chave_texto(nome)[:300], linha[coluna])
                )
            else:
                entidade = linha[coluna]
            contagem[entidade] = contagem.get(entidade, 0) + 1
            for i, obj in enumerate(OBJETIVOS, start=1):
                s.add(
                    ResultadoHistorico(
                        ciclo_id=ciclo.id,
                        nivel=nivel,
                        entidade=entidade,
                        linha=contagem[entidade],
                        ods=i,
                        rotulo=_rotulo(linha[obj]),
                        fonte=fonte,
                    )
                )
                n += 1

    gravar("programa", programas, "Programa")
    if areas is not None:
        gravar("unidade", areas, areas.columns[0])
    if diretorias is not None:
        gravar("diretoria", diretorias, diretorias.columns[0])
    s.flush()
    return n


def comparar_com_publicado(s: Session, proc: Processamento) -> pd.DataFrame:
    """Uma linha por (nível, entidade, ODS): rótulo publicado × reprocessado."""
    hist = pd.DataFrame(
        [
            {
                "nivel": h.nivel,
                "entidade": h.entidade,
                "linha": h.linha,
                "ods": h.ods,
                "publicado": h.rotulo,
            }
            for h in s.scalars(
                select(ResultadoHistorico).where(ResultadoHistorico.ciclo_id == proc.ciclo_id)
            )
        ]
    )
    if hist.empty:
        return pd.DataFrame()
    hist = hist[hist["linha"] == 1].drop(columns="linha")
    rot = rotulos_dos_programas(s, proc).rename(
        columns={"codigo": "entidade", "rotulo": "reprocessado"}
    )
    rot["nivel"] = "programa"
    niv = tabela_niveis(s, proc)
    unidades = {
        u.sigla: u for u in s.scalars(select(Unidade).where(Unidade.ciclo_id == proc.ciclo_id))
    }
    if not niv.empty:
        niv = niv.rename(columns={"sigla": "entidade", "rotulo": "reprocessado"})
        niv["nivel"] = niv["entidade"].map(
            lambda x: (
                "diretoria" if x in unidades and unidades[x].nivel == "Diretoria" else "unidade"
            )
        )
    juntos = pd.concat(
        [
            rot[["nivel", "entidade", "ods", "reprocessado"]],
            niv[["nivel", "entidade", "ods", "reprocessado"]] if not niv.empty else None,
        ]
    )
    tabela = hist.merge(juntos, on=["nivel", "entidade", "ods"], how="left")
    tabela["situacao"] = tabela.apply(
        lambda r: (
            "sem resultado"
            if pd.isna(r["reprocessado"])
            else ("igual" if r["reprocessado"] == r["publicado"] else "diferente")
        ),
        axis=1,
    )
    return tabela


def resumo_comparacao(tabela: pd.DataFrame) -> pd.DataFrame:
    """Concordância por nível (só onde há resultado reprocessado)."""
    if tabela.empty:
        return tabela

    def conta(g):
        com = g[g["situacao"] != "sem resultado"]
        return pd.Series(
            {
                "entidades_publicadas": g["entidade"].nunique(),
                "entidades_reprocessadas": com["entidade"].nunique(),
                "celulas_comparadas": len(com),
                "iguais": int((com["situacao"] == "igual").sum()),
                "concordancia": (com["situacao"] == "igual").mean() if len(com) else None,
            }
        )

    return tabela.groupby("nivel").apply(conta, include_groups=False).reset_index()


def reprocessar_ano(
    s: Session,
    org: Organizacao,
    ano: int,
    respostas: list[tuple[str, int | None]],
    programas: pd.DataFrame,
    areas: pd.DataFrame | None = None,
    diretorias: pd.DataFrame | None = None,
    usuario_id: int | None = None,
):
    """Fluxo completo de um ano histórico. Devolve (processamento, comparação)."""
    from ods_core.banco.agregacao import agregar_processamento
    from ods_core.banco.modelos import Resposta
    from ods_core.banco.resultados import importar_coleta, processar_ciclo
    from ods_core.leitura import ler_export_cognito

    if s.scalar(select(Ciclo).where(Ciclo.organizacao_id == org.id, Ciclo.ano == ano)):
        raise ValueError(f"já existe um ciclo {ano}: arquive-o ou use outro banco")
    coletas = [ler_export_cognito(arq, filtro) for arq, filtro in respostas]
    ciclo = montar_ciclo_historico(s, org, ano, programas, usuario_id, coletas)
    for coleta in coletas:
        importar_coleta(s, ciclo, coleta, "cognito", usuario_id)
    guardar_publicado(s, ciclo, programas, areas, diretorias)
    textos = [
        r.programa_texto for r in s.scalars(select(Resposta).where(Resposta.ciclo_id == ciclo.id))
    ]
    proc, _ = processar_ciclo(
        s, ciclo, correcoes_programa=correcoes_por_nome(s, ciclo, textos), usuario_id=usuario_id
    )
    agregar_processamento(s, proc, usuario_id=usuario_id)
    registrar(s, "reprocessar_historico", "ciclo", ciclo.id, usuario_id, ano=ano)
    return proc, comparar_com_publicado(s, proc)
