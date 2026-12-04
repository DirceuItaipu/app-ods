"""Agregação por nível (§6.8), revisão de agregados e publicação — dados fictícios."""

from datetime import date, timedelta

import pandas as pd
import pytest
from sqlalchemy import select
from test_acesso_coleta import respostas_padrao

from ods_core.agregacao import (
    agregar_rotulos,
    ponderacao_orcamento,
    tabela_dos_rotulos,
)
from ods_core.banco.acesso import ErroAcesso
from ods_core.banco.agregacao import (
    agregar_processamento,
    orcamento_por_rotulo,
    processamento_visivel,
    publicar,
    revisar_rotulo_unidade,
    tabela_niveis,
)
from ods_core.banco.cadastros import (
    adicionar_programa,
    adicionar_unidade,
    criar_ciclo,
    criar_organizacao,
    mudar_estado,
    obter_ou_criar_usuario,
)
from ods_core.banco.coleta import salvar_resposta
from ods_core.banco.modelos import ResultadoUnidade
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.banco.resultados import processar_ciclo
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.classificacao import NAO_ADERENTE
from ods_core.parametros import Parametros
from ods_core.referencia import base_padrao


def _serie(valores: dict[int, str]) -> pd.Series:
    return pd.Series({o: valores.get(o, NAO_ADERENTE) for o in range(1, 18)})


# --- Núcleo --------------------------------------------------------------------


def test_tabela_dos_rotulos_conta_os_filhos():
    t = tabela_dos_rotulos({"a": _serie({1: "Alta"}), "b": _serie({1: "Baixa", 2: "Média"})})
    assert t.loc[1, "Alta"] == 1 and t.loc[1, "Baixa"] == 1
    assert t.loc[2, "Média"] == 1 and t.loc[2, "Não se Aplica"] == 1
    assert (t.sum(axis=1) == 2).all()


def test_filho_unico_herda_os_rotulos():
    unico = _serie({7: "Alta", 9: "Média"})
    c = agregar_rotulos({"p": unico}, "teste")
    assert (
        c.rotulos["rotulo"].equals(unico.rename("rotulo")) or (c.rotulos["rotulo"] == unico).all()
    )
    assert set(c.rotulos["regra"]) == {"filho_unico"}


def test_todos_iguais_viram_categoria_unica():
    c = agregar_rotulos({"a": _serie({}), "b": _serie({})}, "teste")
    assert (c.rotulos["rotulo"] == NAO_ADERENTE).all()
    assert set(c.rotulos["regra"]) == {"categoria_unica"}


def test_agregacao_de_varios_filhos_preserva_padrao_comum():
    filhos = {f"p{i}": _serie({6: "Alta", 7: "Alta", 12: "Média", 13: "Baixa"}) for i in range(4)}
    filhos["p4"] = _serie({6: "Média", 7: "Alta", 12: "Baixa"})
    c = agregar_rotulos(filhos, "teste", Parametros())
    r = c.rotulos["rotulo"]
    assert r[7] == "Alta" and r[1] == NAO_ADERENTE


def test_ponderacao_orcamento():
    rot = pd.DataFrame(
        {
            "codigo": ["a", "b", "a", "b"],
            "ods": [1, 1, 2, 2],
            "rotulo": ["Alta", "Baixa", "Alta", "Alta"],
        }
    )
    p = ponderacao_orcamento(rot, {"a": 300.0, "b": 100.0}).set_index(["ods", "rotulo"])
    assert p.loc[(1, "Alta"), "participacao"] == pytest.approx(0.75)
    assert p.loc[(2, "Alta"), "participacao"] == pytest.approx(1.0)


# --- Banco: hierarquia, revisão e publicação ------------------------------------


@pytest.fixture
def ciclo_processado(tmp_path):
    m = criar_motor(f"sqlite:///{tmp_path / 'ag.db'}")
    migrar(m)
    with fabrica_sessoes(m)() as s:
        org = criar_organizacao(s, "Organização Fictícia")
        v = importar_base_referencia(s, base_padrao())
        importar_criterios_padrao(s, org)
        ciclo = criar_ciclo(
            s,
            org,
            2025,
            Parametros(simulacoes_monte_carlo=300),
            v.id,
            date.today() + timedelta(days=10),
        )
        admin = obter_ou_criar_usuario(s, org, "Admin", "admin@exemplo.org", "administrador")
        leitor = obter_ou_criar_usuario(s, org, "Leitor", "leitor@exemplo.org", "leitor")
        g = obter_ou_criar_usuario(s, org, "Gestora", "g@exemplo.org")
        adicionar_unidade(s, ciclo, "DIR", "Diretoria", "Diretoria")
        d1 = adicionar_unidade(s, ciclo, "D1", "Departamento 1", "Departamento", "DIR")
        d2 = adicionar_unidade(s, ciclo, "D2", "Departamento 2", "Departamento", "DIR")
        padroes = {
            "000000001": (d1, (6, 7), (12,), (13,), 100.0),
            "000000002": (d1, (6,), (7, 12), (13,), 300.0),
            "000000003": (d2, (3,), (4,), (5,), 50.0),
        }
        progs = {
            c: adicionar_programa(s, ciclo, c, f"P{c[-1]}", u, g, [], orc)
            for c, (u, _, _, _, orc) in padroes.items()
        }
        mudar_estado(s, ciclo, "coleta_aberta")
        for c, (_, a, me, b, _) in padroes.items():
            salvar_resposta(
                s, ciclo, progs[c], g, respostas_padrao(s, ciclo, a, me, b), enviar=True
            )
        proc, _ = processar_ciclo(s, ciclo)
        s.commit()
        yield s, ciclo, proc, admin, leitor


def test_agregar_na_hierarquia(ciclo_processado):
    s, _, proc, admin, _ = ciclo_processado
    assert agregar_processamento(s, proc, usuario_id=admin.id) == 4  # D1, D2, DIR, organização
    niveis = tabela_niveis(s, proc)
    assert set(niveis["sigla"]) == {"D1", "D2", "DIR", "ORG"}
    assert len(niveis) == 4 * 18  # ciclos novos incluem o ODS 18
    d2 = niveis[niveis["sigla"] == "D2"].set_index("ods")
    assert set(d2["regra"]) == {"filho_unico"}  # D2 tem um só programa
    assert d2.loc[3, "rotulo"] == "Alta"
    org = niveis[niveis["sigla"] == "ORG"]
    assert (org["n_filhos"] == 1).all()  # a organização tem um filho: a diretoria


def test_metodo_alternativo_por_respostas(ciclo_processado):
    s, _, proc, admin, _ = ciclo_processado
    assert agregar_processamento(s, proc, "respostas", admin.id) == 4
    niveis = tabela_niveis(s, proc, "respostas")
    assert niveis[niveis["sigla"] == "DIR"]["n_filhos"].iloc[0] == 3  # todos os programas


def test_revisao_de_agregado_sobrevive_ao_recalculo(ciclo_processado):
    s, _, proc, admin, leitor = ciclo_processado
    agregar_processamento(s, proc)
    alvo = s.scalar(
        select(ResultadoUnidade).where(
            ResultadoUnidade.ods == 1, ResultadoUnidade.unidade_id.is_not(None)
        )
    )
    with pytest.raises(ValueError, match="Justificativa"):
        revisar_rotulo_unidade(s, alvo.id, "Baixa", "", admin)
    with pytest.raises(ErroAcesso):
        revisar_rotulo_unidade(s, alvo.id, "Baixa", "motivo", leitor)
    revisar_rotulo_unidade(s, alvo.id, "Baixa", "Decisão do comitê", admin)
    uid = alvo.unidade_id
    agregar_processamento(s, proc)
    novo = s.scalar(
        select(ResultadoUnidade).where(
            ResultadoUnidade.ods == 1, ResultadoUnidade.unidade_id == uid
        )
    )
    assert novo.rotulo_final == "Baixa" and novo.justificativa == "Decisão do comitê"


def test_publicacao_e_visibilidade(ciclo_processado):
    s, ciclo, proc, admin, leitor = ciclo_processado
    assert processamento_visivel(s, ciclo, admin).id == proc.id
    assert processamento_visivel(s, ciclo, leitor) is None  # nada publicado ainda
    with pytest.raises(ErroAcesso):
        publicar(s, ciclo, proc, leitor)
    for estado in ("coleta_fechada", "em_processamento", "em_revisao"):
        mudar_estado(s, ciclo, estado)
    publicar(s, ciclo, proc, admin)
    assert ciclo.estado == "publicado" and ciclo.processamento_publicado_id == proc.id
    assert processamento_visivel(s, ciclo, leitor).id == proc.id


def test_orcamento_por_rotulo(ciclo_processado):
    s, _, proc, _, _ = ciclo_processado
    t = orcamento_por_rotulo(s, proc)
    soma = t.groupby("ods")["participacao"].sum()
    assert soma.round(9).eq(1.0).all()


def test_exportacoes(ciclo_processado):
    import io
    import zipfile

    from ods_core.banco.exportacao import csv_zip, excel, power_bi, tabelas_de_resultado

    s, _, proc, _, _ = ciclo_processado
    agregar_processamento(s, proc)
    t = tabelas_de_resultado(s, proc, anonimizar=True)
    assert set(t["situacao_programas"]["gestor_efetivo"]) == {"Gestor 1"}
    assert "Gestora" not in t["situacao_programas"].to_csv()
    assert len(t["rotulos_programas_largo"]) == 3
    with zipfile.ZipFile(io.BytesIO(power_bi(s, proc, anonimizar=True))) as z:
        nomes = set(z.namelist())
        assert {"ods_programas.csv", "ods_departamento.csv", "ods_diretoria.csv"} <= nomes
        cab = z.read("ods_programas.csv").decode().splitlines()[0].split(";")
        assert cab[:5] == ["Area", "Programa", "Orçamento", "Gestor", "Ano"]
        assert cab[-1] == "Objetivo 18"
    assert excel(s, proc)[:2] == b"PK" and csv_zip(s, proc)[:2] == b"PK"


def test_artefatos_permitem_redesenhar_os_graficos(ciclo_processado):
    from ods_core.banco.modelos import Artefato
    from ods_core.graficos import dendrograma, mapa_perceptual

    s, _, proc, _, _ = ciclo_processado
    agregar_processamento(s, proc)
    artes = s.scalars(select(Artefato).where(Artefato.processamento_id == proc.id)).all()
    assert any(a.tipo == "classificacao" for a in artes)
    assert any(a.tipo.startswith("agregacao:") for a in artes)
    desenhados = 0
    for a in artes:
        if a.conteudo.get("dendrograma"):
            assert a.conteudo["folhas"] and len(a.conteudo["folhas"]) == len(
                a.conteudo["coordenadas_linhas"]["indice"]
            )
            assert dendrograma(a.conteudo)[:4] == b"\x89PNG"
            desenhados += 1
        mapa = mapa_perceptual(a.conteudo)
        assert mapa is None or mapa[:4] == b"\x89PNG"
    assert desenhados >= 1


def test_relatorio_word(ciclo_processado):
    import io

    from docx import Document

    from ods_core.banco.relatorio import docx_para_pdf, gerar_docx, libreoffice

    s, _, proc, _, _ = ciclo_processado
    agregar_processamento(s, proc)
    dados = gerar_docx(s, proc, anonimizar=True)
    doc = Document(io.BytesIO(dados))
    titulos = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    for t in (
        "Sumário",
        "Introdução",
        "Análise de concordância",
        "Análise de significância",
        "Análise de correspondência e clusterização",
        "Agregação por nível da estrutura",
        "Revisões do administrador",
        "Anexo — parâmetros e versões",
    ):
        assert t in titulos
    texto = "\n".join(p.text for p in doc.paragraphs) + "".join(
        c.text for t in doc.tables for r in t.rows for c in r.cells
    )
    assert "Gestora" not in texto and "Gestor 1" in texto  # anonimizado
    assert "VERSÃO PRELIMINAR" in texto  # ainda não publicado
    assert len(doc.inline_shapes) >= 3  # mapas e dendrogramas
    if libreoffice():  # só onde o LibreOffice existe (imagem Docker)
        assert docx_para_pdf(dados)[:4] == b"%PDF"
