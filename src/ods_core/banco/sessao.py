"""Conexão com o banco e migrações.

O endereço vem da variável de ambiente ``ODS_BANCO_URL`` (padrão: SQLite em
``dados/ods.db``). Exemplos:

    sqlite:///dados/ods.db
    postgresql+psycopg://usuario:senha@servidor:5432/ods
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

URL_PADRAO = "sqlite:///dados/ods.db"
PASTA_MIGRACOES = Path(__file__).parent / "migracoes"


def url_banco() -> str:
    return os.environ.get("ODS_BANCO_URL", URL_PADRAO)


def criar_motor(url: str | None = None) -> Engine:
    url = url or url_banco()
    if url.startswith("sqlite:///") and ":memory:" not in url:
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    motor = create_engine(url)
    if motor.dialect.name == "sqlite":

        @event.listens_for(motor, "connect")
        def _pragmas(conexao, _registro):  # pragma: no cover - executado pelo driver
            cur = conexao.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            if ":memory:" not in url:
                cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return motor


def fabrica_sessoes(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=motor, expire_on_commit=False)


def configuracao_alembic(url: str):
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(PASTA_MIGRACOES))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def migrar(motor: Engine) -> None:
    """Cria ou atualiza as tabelas até a versão mais recente (``alembic upgrade head``)."""
    from alembic import command

    cfg = configuracao_alembic(str(motor.url.render_as_string(hide_password=False)))
    with motor.begin() as conexao:
        cfg.attributes["connection"] = conexao
        command.upgrade(cfg, "head")


def backup(motor: Engine, pasta: str | Path) -> Path:
    """Cópia consistente do banco SQLite (API de backup do SQLite: segura com o app no ar).

    Para PostgreSQL use ``pg_dump`` (rotina documentada no guia de instalação).
    """
    from datetime import datetime

    if motor.dialect.name != "sqlite":
        raise ValueError("Backup automático só para SQLite; no PostgreSQL use pg_dump.")
    destino_dir = Path(pasta)
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"ods_{datetime.now():%Y-%m-%d_%H%M%S}.db"
    import sqlite3

    origem = motor.raw_connection()
    try:
        alvo = sqlite3.connect(destino)
        try:
            origem.driver_connection.backup(alvo)
        finally:
            alvo.close()
    finally:
        origem.close()
    return destino
