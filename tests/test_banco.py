import csv
from datetime import date

import pandas as pd
import pytest
from conftest import METAS, montar_coleta, resposta_padrao
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import DatabaseError

from ods_core.banco.cadastros import (
    ErroCadastro,
    adicionar_programa,
    adicionar_unidade,
    cadastro_do_ciclo,
    copiar_ciclo,
    criar_ciclo,
    criar_organizacao,
    exportar_cadastro_excel,
    importar_cadastro_excel,
    mudar_estado,
    obter_ou_criar_usuario,
)
from ods_core.banco.modelos import (
    Auditoria,
    CriterioNivel,
    Ocorrencia,
    ProgramaProcessado,
    RefMeta,
    ResultadoPrograma,
    Unidade,
)
from ods_core.banco.referencia import ErroReferencia, importar_base_referencia, importar_criterios
from ods_core.banco.resultados import (
    coleta_do_ciclo,
    importar_coleta,
    processar_ciclo,
    revisar_rotulo,
)
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar
from ods_core.constantes import ALTA, NAO_SE_APLICA
from ods_core.parametros import Parametros


@pytest.fixture
def motor(tmp_path):
    m = criar_motor(f"sqlite:///{tmp_path / 'teste.db'}")
    migrar(m)
    return m


@pytest.fixture
def s(motor):
    with fabrica_sessoes(motor)() as sessao:
        yield sessao


@pytest.fixture
def org(s):
    return criar_organizacao(s, "Organização Fictícia")


def test_migracao_e_modo_wal(motor):
    tabelas = set(inspect(motor).get_table_names())
    assert {"ciclo", "programa", "resposta", "resultado_programa", "auditoria"} <= tabelas
    with motor.connect() as c:
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"


def test_auditoria_e_imutavel(s, org):
    s.commit()
    assert s.scalar(select(func.count(Auditoria.id))) == 1
    for sql in ("UPDATE auditoria SET acao = 'x'", "DELETE FROM auditoria"):
        with pytest.raises(DatabaseError, match="imutavel"):
            s.execute(text(sql))
        s.rollback()


def test_cadastro_ciclo_estrutura_e_programa(s, org):
    ciclo = criar_ciclo(s, org, 2025, prazo_coleta=date(2025, 6, 30))
    dir_ = adicionar_unidade(s, ciclo, "DIR", "Diretoria X", "Diretoria")
    sup = adicionar_unidade(s, ciclo, "SUP", "Superintendência Y", "Superintendência", "DIR")
    assert sup.pai_id == dir_.id
    with pytest.raises(ErroCadastro):
        adicionar_unidade(s, ciclo, "X", "X", "Departamento", "NAO_EXISTE")
    ana = obter_ou_criar_usuario(s, org, "Ana Souza", "ana@exemplo.org")
    beto = obter_ou_criar_usuario(s, org, "Beto Lima", "beto@exemplo.org")
    assert obter_ou_criar_usuario(s, org, "ANA SOUZA", "ANA@exemplo.org") is ana
    p = adicionar_programa(s, ciclo, "000000001", "Programa A", sup, ana, [beto], 1000.0, 2025)
    assert {u.nome for u in p.respondentes} == {"Ana Souza", "Beto Lima"}
    cad = cadastro_do_ciclo(s, ciclo)
    assert cad.gestor_efetivo == {"000000001": "Ana Souza"}
    assert cad.orcamento_oficial == {"000000001": 1000.0}
    assert ciclo.parametros["anacor_proporcoes"] is True


def test_transicoes_de_estado(s, org):
    ciclo = criar_ciclo(s, org, 2025)
    with pytest.raises(ErroCadastro, match="transição"):
        mudar_estado(s, ciclo, "publicado")
    for estado in (
        "coleta_aberta",
        "coleta_fechada",
        "em_processamento",
        "em_revisao",
        "publicado",
    ):
        mudar_estado(s, ciclo, estado)
    assert ciclo.estado == "publicado"
    acoes = s.scalars(select(Auditoria.acao)).all()
    assert acoes.count("mudar_estado") == 5


def test_copiar_ciclo(s, org):
    c1 = criar_ciclo(s, org, 2024, Parametros(corte_concordancia=0.75))
    adicionar_unidade(s, c1, "DIR", "Diretoria", "Diretoria")
    adicionar_unidade(s, c1, "DEP", "Departamento", "Departamento", "DIR")
    ana = obter_ou_criar_usuario(s, org, "Ana", "ana@x.org")
    dep = s.scalar(select(Unidade).where(Unidade.sigla == "DEP"))
    adicionar_programa(s, c1, "000000001", "P1", dep, ana, [], 10.0)
    s.add(CriterioNivel(ciclo_id=c1.id, meta_codigo="1.1", nivel=ALTA, texto="Critério"))
    c2 = copiar_ciclo(s, c1, 2025)
    unidades = {u.sigla: u for u in s.scalars(select(Unidade).where(Unidade.ciclo_id == c2.id))}
    assert unidades["DEP"].pai_id == unidades["DIR"].id
    assert [p.codigo for p in c2.programas] == ["000000001"]
    assert c2.programas[0].gestor_efetivo is ana
    assert c2.parametros["corte_concordancia"] == 0.75
    assert s.scalar(select(func.count()).where(CriterioNivel.ciclo_id == c2.id)) == 1


def test_excel_ida_e_volta(s, org, tmp_path):
    c1 = criar_ciclo(s, org, 2024)
    adicionar_unidade(s, c1, "DIR", "Diretoria", "Diretoria")
    ana = obter_ou_criar_usuario(s, org, "Ana", "ana@x.org")
    beto = obter_ou_criar_usuario(s, org, "Beto", "beto@x.org")
    dir_ = s.scalar(select(Unidade).where(Unidade.sigla == "DIR"))
    adicionar_programa(s, c1, "000000001", "P1", dir_, ana, [beto], 99.5, 2024)
    arquivo = tmp_path / "cadastro.xlsx"
    exportar_cadastro_excel(s, c1, arquivo)

    c2 = criar_ciclo(s, org, 2025)
    rel = importar_cadastro_excel(s, c2, arquivo)
    assert rel.ok, rel.erros
    assert (rel.unidades, rel.gestores, rel.programas) == (1, 2, 1)
    p = c2.programas[0]
    assert p.gestor_efetivo is ana and float(p.orcamento_oficial) == 99.5
    assert {u.nome for u in p.respondentes} == {"Ana", "Beto"}


def test_excel_fora_do_padrao_e_recusado_sem_gravar(s, org, tmp_path):
    c = criar_ciclo(s, org, 2025)
    arquivo = tmp_path / "ruim.xlsx"
    exportar_cadastro_excel(s, None, arquivo)
    with pd.ExcelWriter(arquivo, mode="a", if_sheet_exists="replace") as xl:
        pd.DataFrame(
            [["01234", "Truncado", "NAO", "x@x.org", "", "abc", None, True]],
            columns=[
                "codigo",
                "nome",
                "unidade",
                "gestor_efetivo_email",
                "respondentes_emails",
                "orcamento_oficial",
                "ano_execucao",
                "ativo",
            ],
        ).to_excel(xl, sheet_name="programas", index=False)
    rel = importar_cadastro_excel(s, c, arquivo)
    assert not rel.ok
    texto = " ".join(rel.erros)
    assert "código inválido" in texto and "unidade 'NAO'" in texto
    assert "não listado" in texto and "orçamento inválido" in texto
    assert c.programas == []

    pd.DataFrame({"x": [1]}).to_excel(arquivo, index=False)
    assert "aba ausente" in importar_cadastro_excel(s, c, arquivo).erros[0]


# --- Base de referência e critérios ------------------------------------------


def _base_ficticia(pasta):
    pasta.mkdir()
    linhas = {
        "objetivos": [{"ods": 1, "nome_curto": "Obj 1", "descricao": "Descrição"}],
        "metas": [
            {
                "codigo": "1.1",
                "ods": 1,
                "ordem": 1,
                "codigos_nacionais": "1.1N",
                "tipo": "nacional",
                "igual_ao_global": "True",
                "texto_global": "G",
                "texto_nacional": "N",
                "texto_exibido": "N",
                "nota": "",
            },
            {
                "codigo": "1.a",
                "ods": 1,
                "ordem": 2,
                "codigos_nacionais": "",
                "tipo": "somente_global",
                "igual_ao_global": "False",
                "texto_global": "G2",
                "texto_nacional": "",
                "texto_exibido": "G2",
                "nota": "Meta global sem adaptação nacional",
            },
        ],
        "indicadores": [
            {"codigo": "1.1.1", "meta": "1.1", "tipo": "global", "nome": "I", "status": "Produzido"}
        ],
        "versao": [{"fonte": "Teste", "data_extracao": "2026-12-04"}],
    }
    for nome, dados in linhas.items():
        with open(pasta / f"{nome}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(dados[0]))
            w.writeheader()
            w.writerows(dados)
    return pasta


def test_importar_base_referencia(s, tmp_path):
    v = importar_base_referencia(s, _base_ficticia(tmp_path / "base"))
    metas = s.scalars(
        select(RefMeta).where(RefMeta.versao_id == v.id).order_by(RefMeta.ordem)
    ).all()
    assert [m.codigo for m in metas] == ["1.1", "1.a"]
    assert metas[0].igual_ao_global is True and metas[1].nota.startswith("Meta global")
    assert v.data_extracao == date(2026, 12, 4)


def test_base_referencia_invalida(s, tmp_path):
    pasta = _base_ficticia(tmp_path / "base")
    (pasta / "indicadores.csv").write_text("codigo,meta\n1.1.1,9.9\n", encoding="utf-8")
    with pytest.raises(ErroReferencia):
        importar_base_referencia(s, pasta)


def test_criterios_padrao_sao_copiados_para_novo_ciclo(s, org):
    df = pd.DataFrame(
        [{"meta": "1.1", "Alta": "A", "Média": "M", "Baixa": "B", "Não se Aplica": "N"}]
    )
    assert importar_criterios(s, org, df) == 4
    ciclo = criar_ciclo(s, org, 2025)
    textos = {
        c.nivel: c.texto
        for c in s.scalars(select(CriterioNivel).where(CriterioNivel.ciclo_id == ciclo.id))
    }
    assert textos == {"Alta": "A", "Média": "M", "Baixa": "B", "Não se Aplica": "N"}
    with pytest.raises(ErroReferencia):
        importar_criterios(s, org, pd.DataFrame({"meta": ["1.1"]}))


# --- Fluxo completo: coleta → processamento → revisão -------------------------


def test_fluxo_completo_no_banco(s, org):
    ciclo = criar_ciclo(s, org, 2025, Parametros(simulacoes_monte_carlo=500))
    ana = obter_ou_criar_usuario(s, org, "Ana", "ana@x.org")
    beto = obter_ou_criar_usuario(s, org, "Beto", "beto@x.org")
    adicionar_programa(s, ciclo, "000000001", "Concentrado", None, ana, [])
    adicionar_programa(s, ciclo, "000000002", "Dois respondentes", None, beto, [ana])
    coleta = montar_coleta(
        [
            {"programa": "000000001 : Concentrado", "gestor": "Ana", "itens": resposta_padrao()},
            {
                "programa": "000000002 : Dois",
                "gestor": "Beto",
                "itens": resposta_padrao((6,), (8,), (11,)),
            },
            {
                "programa": "000000002 : Dois",
                "gestor": "Ana",
                "itens": resposta_padrao((6,), (8,), (11,)),
            },
        ]
    )
    importar_coleta(s, ciclo, coleta)
    assert len(coleta_do_ciclo(s, ciclo).respostas) == 3

    proc, resultado = processar_ciclo(s, ciclo)
    assert proc.parametros["simulacoes_monte_carlo"] == 500
    prog = {p.programa_codigo: p for p in s.scalars(select(ProgramaProcessado))}
    assert prog["000000001"].situacao == "incluido"
    assert prog["000000002"].decisao == "gestor_efetivo"  # Beto, pelo cadastro
    rotulos = s.scalars(
        select(ResultadoPrograma).where(ResultadoPrograma.programa_codigo == "000000001")
    ).all()
    assert len(rotulos) == 17
    assert {r.ods: r.rotulo_auto for r in rotulos}[7] == ALTA

    with pytest.raises(ValueError, match="justificativa"):
        revisar_rotulo(s, proc.id, "000000001", 1, "Baixa", " ", ana.id)
    r = revisar_rotulo(s, proc.id, "000000001", 1, "Baixa", "Revisão de teste", ana.id)
    assert r.rotulo_auto == "Não aderente" and r.rotulo_final == "Baixa"
    s.commit()
    assert "revisar_rotulo" in s.scalars(select(Auditoria.acao)).all()
    assert s.scalar(select(func.count(Ocorrencia.id))) >= 0


def test_resposta_com_valor_vazio_vira_pendencia_no_banco(s, org):
    ciclo = criar_ciclo(s, org, 2025, Parametros(simulacoes_monte_carlo=200))
    itens = resposta_padrao()
    itens[METAS[0]] = None
    importar_coleta(
        s, ciclo, montar_coleta([{"programa": "000000001 : P", "gestor": "Ana", "itens": itens}])
    )
    proc, _ = processar_ciclo(s, ciclo)
    tipos = s.scalars(select(Ocorrencia.tipo).where(Ocorrencia.processamento_id == proc.id)).all()
    assert "pendencia" in tipos
    assert NAO_SE_APLICA in resposta_padrao().values()


def test_base_padrao_distribuida_com_o_app(s):
    """A base ODS Brasil revisada (pública) vem no pacote e é importável sem internet."""
    from collections import Counter

    from ods_core.metas import METAS_POR_ODS
    from ods_core.referencia import base_padrao

    v = importar_base_referencia(s, base_padrao())
    metas = s.scalars(select(RefMeta).where(RefMeta.versao_id == v.id)).all()
    assert len(metas) == 179
    por_ods = Counter(m.ods for m in metas)
    assert {o: por_ods[o] for o in range(1, 18)} == METAS_POR_ODS
    assert por_ods[18] == 10
    tipos = {m.codigo: m.tipo for m in metas}
    assert tipos["2.5"] == tipos["5.b"] == "desdobrada"
    assert tipos["8.a"] == tipos["17.2"] == tipos["17.8"] == "somente_global"
    assert all(m.texto_exibido for m in metas)


def test_criterios_padrao_cobrem_a_base(s, org):
    """Critérios de fábrica: 4 níveis para cada uma das 179 metas, sem "Alta" repetido."""
    from ods_core.banco.referencia import importar_criterios_padrao
    from ods_core.referencia import base_padrao, criterios_padrao

    df = pd.read_csv(criterios_padrao(), dtype=str)
    metas_base = set(pd.read_csv(base_padrao() / "metas.csv", dtype=str)["codigo"])
    assert set(df["meta"]) == metas_base
    assert not df[["Alta", "Média", "Baixa", "Não se Aplica"]].isna().any().any()
    assert not df["Alta"].duplicated().any()
    assert "objetivo?n=18" in df.set_index("meta").at["18.1", "Alta"]
    assert importar_criterios_padrao(s, org) == 179 * 4
    ciclo = criar_ciclo(s, org, 2025)
    n = s.scalar(select(func.count()).where(CriterioNivel.ciclo_id == ciclo.id))
    assert n == 179 * 4


def test_processar_ciclo_sem_respostas_da_mensagem_clara(s, org):
    ciclo = criar_ciclo(s, org, 2025)
    with pytest.raises(ValueError, match="Nenhuma resposta enviada"):
        processar_ciclo(s, ciclo)


def test_backup_consistente(motor, s, org, tmp_path):
    from ods_core.banco.sessao import backup

    s.commit()
    destino = backup(motor, tmp_path / "copias")
    copia = criar_motor(f"sqlite:///{destino}")
    with copia.connect() as c:
        assert c.execute(text("PRAGMA integrity_check")).scalar() == "ok"
        assert c.execute(text("SELECT nome FROM organizacao")).scalar() == "Organização Fictícia"
