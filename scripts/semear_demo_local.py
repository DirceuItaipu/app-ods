"""Cria um banco LOCAL de demonstração com dados fictícios, para testar a interface.

Uso:
    ODS_BANCO_URL=sqlite:///dados/demo_interface.db python scripts/semear_demo_local.py

Cria organização, ciclo com coleta aberta, 3 programas e 3 gestores inventados e um
administrador de teste. A senha do administrador (aleatória) e os links dos gestores
são gravados em ``dados/credenciais_demo.txt`` (pasta ignorada pelo Git). Nunca use
este banco para dados reais.
"""

from __future__ import annotations

import secrets
from datetime import date, timedelta
from pathlib import Path

from ods_core.banco.acesso import definir_senha, gerar_link
from ods_core.banco.cadastros import (
    adicionar_programa,
    adicionar_unidade,
    criar_ciclo,
    criar_organizacao,
    mudar_estado,
    obter_ou_criar_usuario,
)
from ods_core.banco.referencia import importar_base_referencia, importar_criterios_padrao
from ods_core.banco.sessao import criar_motor, fabrica_sessoes, migrar, url_banco
from ods_core.parametros import Parametros
from ods_core.referencia import base_padrao

ARQUIVO = Path("dados/credenciais_demo.txt")
ENDERECO = "http://localhost:8502"


def main() -> None:
    if "demo" not in url_banco():
        raise SystemExit("Por segurança, use um banco cujo nome contenha 'demo'.")
    motor = criar_motor()
    migrar(motor)
    with fabrica_sessoes(motor)() as s:
        org = criar_organizacao(s, "Organização de Demonstração")
        versao = importar_base_referencia(s, base_padrao())
        importar_criterios_padrao(s, org)
        ciclo = criar_ciclo(
            s,
            org,
            date.today().year,
            Parametros(simulacoes_monte_carlo=2000),
            versao.id,
            date.today() + timedelta(days=30),
        )
        dir_ = adicionar_unidade(s, ciclo, "DIR", "Diretoria Exemplo", "Diretoria")
        dep = adicionar_unidade(s, ciclo, "DEP", "Departamento Exemplo", "Departamento", "DIR")
        admin = obter_ou_criar_usuario(
            s, org, "Admin Demonstração", "admin.demo@exemplo.org", "administrador"
        )
        senha = "Demo" + secrets.token_urlsafe(9) + "7"
        definir_senha(s, admin, senha)
        g1 = obter_ou_criar_usuario(s, org, "Gestora Fictícia Um", "gestora1@exemplo.org")
        g2 = obter_ou_criar_usuario(s, org, "Gestor Fictício Dois", "gestor2@exemplo.org")
        adicionar_programa(s, ciclo, "000000101", "Programa Demonstração A", dep, g1, [], 150000.0)
        adicionar_programa(s, ciclo, "000000102", "Programa Demonstração B", dep, g1, [g2], 80000.0)
        adicionar_programa(s, ciclo, "000000103", "Programa Demonstração C", dir_, g2, [], 50000.0)
        mudar_estado(s, ciclo, "coleta_aberta")
        links = {g.email: gerar_link(s, ciclo, g) for g in (g1, g2)}
        s.commit()
    ARQUIVO.parent.mkdir(exist_ok=True)
    ARQUIVO.write_text(
        "Banco de DEMONSTRAÇÃO (dados fictícios). Não use para dados reais.\n"
        f"Administrador: admin.demo@exemplo.org\nSenha: {senha}\n"
        + "".join(f"Link {e}: {ENDERECO}/?acesso={t}\n" for e, t in links.items()),
        encoding="utf-8",
    )
    ARQUIVO.chmod(0o600)
    print(f"Banco de demonstração criado. Credenciais em {ARQUIVO} (fora do Git).")


if __name__ == "__main__":
    main()
