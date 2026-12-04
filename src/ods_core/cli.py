"""Linha de comando do App ODS (processamento em lote).

ods --version
ods resumo ARQUIVO.xlsx            # processa um export do Cognito e mostra só contagens
ods banco atualizar                # cria/atualiza as tabelas (ODS_BANCO_URL)
ods banco backup [PASTA]           # cópia consistente do banco SQLite (padrão: backups/)
ods referencia importar ORIGEM     # importa a base ODS Brasil (pasta CSV, .xlsx ou "padrao")
ods admin criar                    # cria um administrador (a senha é digitada, sem eco)
ods demo carregar [ARQUIVO]         # ciclo de demonstração (dados anonimizados de demo/)
ods historico reprocessar ANO --respostas ARQ[:ANO] … --programas CSV [--areas CSV]
                                   [--diretorias CSV] [--comparacao SAIDA.xlsx]
"""

from __future__ import annotations

import argparse

from ods_core import __version__


def _resumo(caminho: str) -> int:
    from ods_core.leitura import ler_export_cognito
    from ods_core.pipeline import processar

    resultado = processar(ler_export_cognito(caminho))
    resp = resultado.limpeza.respostas
    print(f"Respostas lidas: {len(resp)}  |  metas: {resultado.limpeza.itens.shape[1]}")
    print("\nSituação das respostas após a limpeza:")
    for situacao, n in resp["situacao"].value_counts().items():
        print(f"  {situacao:<12} {n:>4}")
    prog = resultado.programas
    if not prog.empty:
        print("\nProgramas por decisão de concordância:")
        for decisao, n in prog["decisao"].value_counts().items():
            print(f"  {decisao:<26} {n:>4}")
        print("\nProgramas por situação final:")
        for situacao, n in prog["situacao"].value_counts().items():
            print(f"  {situacao:<26} {n:>4}")
    oc = resultado.ocorrencias
    if not oc.empty:
        print("\nOcorrências (etapa / regra / tipo):")
        contagem = oc.groupby(["etapa", "regra", "tipo"], sort=False).size()
        for (etapa, regra, tipo), n in contagem.items():
            print(f"  {etapa:<13} {regra:<22} {tipo:<13} {n:>4}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ods",
        description="App de Aderência de Programas aos ODS — linha de comando",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="comando")
    p_resumo = sub.add_parser("resumo", help="processa um export do Cognito e mostra contagens")
    p_resumo.add_argument("arquivo")
    p_banco = sub.add_parser("banco", help="banco de dados")
    p_banco.add_argument("acao", choices=["atualizar", "backup"])
    p_banco.add_argument("pasta", nargs="?", default="backups")
    p_ref = sub.add_parser("referencia", help="base de referência ODS Brasil")
    p_ref.add_argument("acao", choices=["importar"])
    p_ref.add_argument("origem", help='pasta CSV, arquivo .xlsx ou "padrao" (base distribuída)')
    p_admin = sub.add_parser("admin", help="administradores")
    p_admin.add_argument("acao", choices=["criar"])
    p_demo = sub.add_parser("demo", help="carrega a demonstração (dados anonimizados)")
    p_demo.add_argument("acao", choices=["carregar"])
    p_demo.add_argument("arquivo", nargs="?")
    p_hist = sub.add_parser("historico", help="reprocessamento de ciclos antigos (§6.10)")
    p_hist.add_argument("acao", choices=["reprocessar"])
    p_hist.add_argument("ano", type=int)
    p_hist.add_argument(
        "--respostas",
        nargs="+",
        required=True,
        help="export(s) do Cognito; ARQ:ANO filtra pela coluna AnoDeExecução",
    )
    p_hist.add_argument("--programas", required=True, help="CSV publicado de programas")
    p_hist.add_argument("--areas", help="CSV publicado de áreas")
    p_hist.add_argument("--diretorias", help="CSV publicado de diretorias")
    p_hist.add_argument("--comparacao", help="grava a comparação detalhada neste .xlsx")
    args = parser.parse_args(argv)

    if args.comando == "resumo":
        return _resumo(args.arquivo)
    if args.comando == "banco":
        from ods_core.banco.sessao import criar_motor, migrar, url_banco

        motor = criar_motor()
        migrar(motor)
        if args.acao == "backup":
            from ods_core.banco.sessao import backup

            print(f"Backup gravado em {backup(motor, args.pasta)}")
            return 0
        print(f"Banco atualizado: {url_banco().split('@')[-1]}")
        return 0
    if args.comando == "referencia":
        from ods_core.banco.referencia import importar_base_referencia
        from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

        motor = criar_motor()
        migrar(motor)
        with fabrica_sessoes(motor)() as s:
            from ods_core.referencia import base_padrao

            origem = base_padrao() if args.origem == "padrao" else args.origem
            v = importar_base_referencia(s, origem)
            s.commit()
            print(
                f"Base importada: versão {v.id}, extraída em {v.data_extracao}, "
                f"{len(v.metas)} metas"
            )
        return 0
    if args.comando == "admin":
        return _criar_admin()
    if args.comando == "historico":
        return _reprocessar(args)
    if args.comando == "demo":
        return _carregar_demo(args.arquivo)
    print(f"App ODS {__version__}")
    return 0


def _carregar_demo(arquivo: str | None) -> int:
    from ods_core.banco.demo import ARQUIVO_PADRAO, carregar_demo
    from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

    motor = criar_motor()
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        try:
            proc = carregar_demo(s, arquivo or ARQUIVO_PADRAO)
        except (ValueError, FileNotFoundError) as e:
            print(f"Não foi possível carregar a demonstração: {e}")
            return 1
        s.commit()
        print(
            f"Demonstração carregada: ciclo 2024, processamento nº {proc.id}. "
            "Abra o app e veja Painel de resultados."
        )
    return 0


def _reprocessar(args) -> int:
    from ods_core.banco.historico import ler_publicado, reprocessar_ano, resumo_comparacao
    from ods_core.banco.modelos import Organizacao
    from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

    respostas = []
    for item in args.respostas:
        caminho, _, filtro = (
            item.rpartition(":") if item.rsplit(":", 1)[-1].isdigit() else (item, "", "")
        )
        respostas.append((caminho or item, int(filtro) if filtro else None))
    ler = lambda c: ler_publicado(c) if c else None  # noqa: E731
    motor = criar_motor()
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        org = s.query(Organizacao).order_by(Organizacao.id).first()
        if org is None:
            print("Crie a organização primeiro (ods admin criar).")
            return 1
        try:
            proc, comparacao = reprocessar_ano(
                s,
                org,
                args.ano,
                respostas,
                ler(args.programas),
                ler(args.areas),
                ler(args.diretorias),
            )
        except ValueError as e:
            print(f"Não foi possível reprocessar: {e}")
            return 1
        s.commit()
        print(f"Ciclo {args.ano} reprocessado (processamento nº {proc.id}).")
        print(resumo_comparacao(comparacao).to_string(index=False))
        if args.comparacao:
            comparacao.to_excel(args.comparacao, index=False)
            print(f"Comparação detalhada: {args.comparacao}")
    return 0


def _criar_admin() -> int:
    """Cria (ou promove) um administrador. A senha é lida sem eco e nunca é exibida."""
    import getpass

    from ods_core.banco.acesso import ErroAcesso, definir_senha
    from ods_core.banco.auditoria import registrar
    from ods_core.banco.cadastros import criar_organizacao, obter_ou_criar_usuario
    from ods_core.banco.modelos import Organizacao
    from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar

    motor = criar_motor()
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        org = s.query(Organizacao).order_by(Organizacao.id).first()
        if org is None:
            nome_org = input("Nome da organização: ").strip()
            if not nome_org:
                print("Nome da organização é obrigatório.")
                return 1
            org = criar_organizacao(s, nome_org)
        nome = input("Nome do administrador: ").strip()
        email = input("E-mail (usado no login): ").strip()
        if not nome or "@" not in email:
            print("Informe nome e e-mail válidos.")
            return 1
        senha = getpass.getpass("Senha (não aparece ao digitar): ")
        if senha != getpass.getpass("Repita a senha: "):
            print("As senhas não conferem. Nada foi gravado.")
            return 1
        usuario = obter_ou_criar_usuario(s, org, nome, email, "administrador")
        usuario.perfil, usuario.ativo = "administrador", True
        try:
            definir_senha(s, usuario, senha, usuario.id)
        except ErroAcesso as e:
            print(e, "Nada foi gravado.")
            s.rollback()
            return 1
        registrar(s, "criar_admin_cli", "usuario", usuario.id, usuario.id)
        s.commit()
        print(f"Administrador {usuario.nome} <{usuario.email}> pronto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
