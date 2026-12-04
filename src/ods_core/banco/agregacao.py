"""Agregação na hierarquia do ciclo, revisão dos agregados e publicação (§6.7, §6.8, §6.9)."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ods_core.agregacao import ROTULOS, agregar_respostas, agregar_rotulos, ponderacao_orcamento
from ods_core.banco.acesso import exigir
from ods_core.banco.auditoria import registrar
from ods_core.banco.cadastros import mudar_estado
from ods_core.banco.modelos import (
    Artefato,
    Ciclo,
    Organizacao,
    Processamento,
    Programa,
    ProgramaProcessado,
    RespostaItem,
    ResultadoPrograma,
    ResultadoUnidade,
    Unidade,
    Usuario,
    agora,
)
from ods_core.banco.resultados import artefatos_classificacao
from ods_core.classificacao import escore_ordinal
from ods_core.parametros import Parametros
from ods_core.significancia import tabela_contingencia

METODOS = ("rotulos_filhos", "respostas")


def rotulos_dos_programas(s: Session, proc: Processamento) -> pd.DataFrame:
    """Rótulo efetivo (revisado, se houver; senão o automático) por programa e ODS."""
    linhas = [
        {
            "codigo": r.programa_codigo,
            "ods": r.ods,
            "rotulo": r.rotulo_final or r.rotulo_auto,
            "rotulo_auto": r.rotulo_auto,
            "revisado": r.rotulo_final is not None,
        }
        for r in s.scalars(
            select(ResultadoPrograma).where(ResultadoPrograma.processamento_id == proc.id)
        )
    ]
    return pd.DataFrame(linhas, columns=["codigo", "ods", "rotulo", "rotulo_auto", "revisado"])


def _parametros(proc: Processamento) -> Parametros:
    campos = Parametros.__dataclass_fields__
    return Parametros(**{k: v for k, v in proc.parametros.items() if k in campos})


def agregar_processamento(
    s: Session, proc: Processamento, metodo: str = "rotulos_filhos", usuario_id: int | None = None
) -> int:
    """Calcula (ou recalcula) os agregados de todas as unidades e da organização.

    Revisões já feitas nos agregados são preservadas. Devolve o nº de níveis agregados.
    """
    if metodo not in METODOS:
        raise ValueError(f"método de agregação desconhecido: {metodo}")
    parametros = _parametros(proc)
    unidades = {
        u.id: u for u in s.scalars(select(Unidade).where(Unidade.ciclo_id == proc.ciclo_id))
    }
    programas = {
        p.codigo: p for p in s.scalars(select(Programa).where(Programa.ciclo_id == proc.ciclo_id))
    }
    rot = rotulos_dos_programas(s, proc)
    por_programa = {c: g.set_index("ods")["rotulo"] for c, g in rot.groupby("codigo")}

    # Tabelas de respostas (método alternativo)
    tabelas, escores = {}, {}
    if metodo == "respostas":
        for pp in s.scalars(
            select(ProgramaProcessado).where(
                ProgramaProcessado.processamento_id == proc.id,
                ProgramaProcessado.situacao == "incluido",
            )
        ):
            itens = pd.Series(
                {
                    i.meta_codigo: i.valor
                    for i in s.scalars(
                        select(RespostaItem).where(RespostaItem.resposta_id == pp.resposta_id)
                    )
                }
            )
            tabelas[pp.programa_codigo] = tabela_contingencia(itens)
            escores[pp.programa_codigo] = escore_ordinal(itens)

    # Revisões existentes (preservadas no recálculo)
    revisoes = {
        (r.unidade_id, r.ods): r
        for r in s.scalars(
            select(ResultadoUnidade).where(
                ResultadoUnidade.processamento_id == proc.id,
                ResultadoUnidade.metodo == metodo,
                ResultadoUnidade.rotulo_final.is_not(None),
            )
        )
    }
    revisoes = {
        k: (r.rotulo_final, r.justificativa, r.revisado_por, r.revisado_em)
        for k, r in revisoes.items()
    }
    s.execute(
        delete(ResultadoUnidade).where(
            ResultadoUnidade.processamento_id == proc.id, ResultadoUnidade.metodo == metodo
        )
    )
    s.execute(
        delete(Artefato).where(
            Artefato.processamento_id == proc.id, Artefato.tipo.like(f"agregacao:{metodo}:%")
        )
    )

    filhos_de: dict[int | None, list[int]] = {}
    for u in unidades.values():
        filhos_de.setdefault(u.pai_id, []).append(u.id)
    programas_de: dict[int | None, list[str]] = {}
    for codigo in por_programa:
        p = programas.get(codigo)
        programas_de.setdefault(p.unidade_id if p else None, []).append(codigo)

    resultado_nivel: dict[int | None, pd.Series] = {}
    descendentes: dict[int | None, list[str]] = {}
    contador = 0

    def processar_nivel(uid: int | None) -> None:
        nonlocal contador
        for filho in filhos_de.get(uid, []):
            processar_nivel(filho)
        descendentes[uid] = list(programas_de.get(uid, [])) + [
            c for f in filhos_de.get(uid, []) for c in descendentes[f]
        ]
        nome = "ORG" if uid is None else unidades[uid].sigla
        chave = f"{proc.id}:{metodo}:{nome}"
        if metodo == "rotulos_filhos":
            filhos = {f"programa {c}": por_programa[c] for c in programas_de.get(uid, [])}
            filhos |= {
                f"unidade {unidades[f].sigla}": resultado_nivel[f]
                for f in filhos_de.get(uid, [])
                if f in resultado_nivel
            }
            if not filhos:
                return
            cla = agregar_rotulos(filhos, chave, parametros)
            n = len(filhos)
        else:
            cods = [c for c in descendentes[uid] if c in tabelas]
            if not cods:
                return
            cla = agregar_respostas(
                [tabelas[c] for c in cods], [escores[c] for c in cods], chave, parametros
            )
            n = len(cods)
        efetivo = cla.rotulos["rotulo"].copy()
        for ods, linha in cla.rotulos.iterrows():
            rev = revisoes.get((uid, int(ods)))
            r = ResultadoUnidade(
                processamento_id=proc.id,
                unidade_id=uid,
                ods=int(ods),
                metodo=metodo,
                n_filhos=n,
                grupo=None if pd.isna(linha["grupo"]) else int(linha["grupo"]),
                categoria=linha["categoria"],
                rotulo_auto=linha["rotulo"],
                regra=linha["regra"],
            )
            if rev:
                r.rotulo_final, r.justificativa, r.revisado_por, r.revisado_em = rev
                efetivo[ods] = rev[0]
            s.add(r)
        s.add(
            Artefato(
                processamento_id=proc.id,
                programa_codigo=None,
                tipo=f"agregacao:{metodo}:{nome}",
                conteudo=artefatos_classificacao(cla),
            )
        )
        resultado_nivel[uid] = efetivo
        contador += 1

    processar_nivel(None)
    s.flush()
    registrar(s, "agregar", "processamento", proc.id, usuario_id, metodo=metodo, niveis=contador)
    return contador


def revisar_rotulo_unidade(
    s: Session, resultado_id: int, rotulo: str, justificativa: str, usuario: Usuario
) -> ResultadoUnidade:
    """Revisão de um agregado (§6.7): justificativa obrigatória, automático preservado."""
    exigir(usuario, "revisar")
    if rotulo not in ROTULOS:
        raise ValueError(f"rótulo inválido: {rotulo!r}")
    if not (justificativa or "").strip():
        raise ValueError("Justificativa obrigatória.")
    r = s.get(ResultadoUnidade, resultado_id)
    if r is None:
        raise ValueError("Resultado não encontrado.")
    anterior = r.rotulo_final or r.rotulo_auto
    r.rotulo_final, r.justificativa = rotulo, justificativa.strip()
    r.revisado_por, r.revisado_em = usuario.id, agora()
    registrar(
        s,
        "revisar_rotulo_unidade",
        "resultado_unidade",
        r.id,
        usuario.id,
        de=anterior,
        para=rotulo,
        justificativa=justificativa.strip(),
    )
    return r


def publicar(s: Session, ciclo: Ciclo, proc: Processamento, usuario: Usuario) -> None:
    """Publica um processamento (ciclo em revisão → publicado)."""
    exigir(usuario, "revisar")
    if proc.ciclo_id != ciclo.id:
        raise ValueError("Processamento de outro ciclo.")
    if ciclo.estado != "publicado":
        mudar_estado(s, ciclo, "publicado", usuario.id)
    ciclo.processamento_publicado_id = proc.id
    registrar(s, "publicar", "ciclo", ciclo.id, usuario.id, processamento=proc.id)


def processamento_visivel(s: Session, ciclo: Ciclo, usuario: Usuario) -> Processamento | None:
    """Administrador vê o último processamento; os demais, só o publicado."""
    if usuario.perfil == "administrador":
        return s.scalar(
            select(Processamento)
            .where(Processamento.ciclo_id == ciclo.id)
            .order_by(Processamento.id.desc())
        )
    if ciclo.processamento_publicado_id:
        return s.get(Processamento, ciclo.processamento_publicado_id)
    return None


def tabela_niveis(s: Session, proc: Processamento, metodo: str = "rotulos_filhos") -> pd.DataFrame:
    """Rótulo efetivo de cada nível (unidade ou organização) por ODS."""
    org = s.scalar(
        select(Organizacao)
        .join(Ciclo, Ciclo.organizacao_id == Organizacao.id)
        .where(Ciclo.id == proc.ciclo_id)
    )
    linhas = []
    for r in s.scalars(
        select(ResultadoUnidade).where(
            ResultadoUnidade.processamento_id == proc.id, ResultadoUnidade.metodo == metodo
        )
    ):
        u = s.get(Unidade, r.unidade_id) if r.unidade_id else None
        linhas.append(
            {
                "id": r.id,
                "unidade_id": r.unidade_id,
                "sigla": u.sigla if u else "ORG",
                "nome": u.nome if u else org.nome,
                "nivel": u.nivel if u else "Organização",
                "ods": r.ods,
                "rotulo": r.rotulo_final or r.rotulo_auto,
                "rotulo_auto": r.rotulo_auto,
                "regra": r.regra,
                "n_filhos": r.n_filhos,
                "revisado": r.rotulo_final is not None,
                "justificativa": r.justificativa,
            }
        )
    return pd.DataFrame(linhas)


def orcamento_por_rotulo(s: Session, proc: Processamento) -> pd.DataFrame:
    """Visão complementar ponderada por orçamento (organização inteira)."""
    rot = rotulos_dos_programas(s, proc)
    orc = {
        p.codigo: float(p.orcamento_oficial)
        for p in s.scalars(select(Programa).where(Programa.ciclo_id == proc.ciclo_id))
        if p.orcamento_oficial
    }
    if rot.empty:
        return pd.DataFrame(columns=["ods", "rotulo", "orcamento", "participacao"])
    return ponderacao_orcamento(rot, orc)
