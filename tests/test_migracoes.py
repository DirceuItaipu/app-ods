"""Migrações com dados: o banco de quem já usa o app precisa atualizar sem perder nada."""

from alembic import command
from sqlalchemy import text

from ods_core.banco.sessao import configuracao_alembic, criar_motor, migrar


def _banco_na_versao(tmp_path, versao: str):
    url = f"sqlite:///{tmp_path / 'migra.db'}"
    motor = criar_motor(url)
    cfg = configuracao_alembic(url)
    with motor.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, versao)
    return motor


def _povoar(motor) -> None:
    with motor.begin() as c:
        c.execute(
            text(
                "INSERT INTO organizacao (id, nome, idioma, moeda, criado_em) "
                "VALUES (1, 'Org', 'pt-BR', 'USD', '2026-01-01')"
            )
        )
        c.execute(
            text(
                "INSERT INTO ciclo (id, organizacao_id, ano, estado, parametros, criado_em) "
                "VALUES (1, 1, 2026, 'rascunho', '{}', '2026-01-01')"
            )
        )
        c.execute(
            text(
                "INSERT INTO unidade (id, ciclo_id, nivel, sigla, nome) "
                "VALUES (1, 1, 'Diretoria', 'DIR', 'Diretoria')"
            )
        )
        c.execute(
            text(
                "INSERT INTO programa (id, ciclo_id, codigo, nome, unidade_id, ativo) "
                "VALUES (1, 1, '000000001', 'P', 1, 1)"
            )
        )
        c.execute(
            text(
                "INSERT INTO processamento (id, ciclo_id, executado_em, versao_app, "
                "parametros, situacao_respostas) VALUES (1, 1, '2026-01-01', '0', '{}', '{}')"
            )
        )


def test_atualiza_banco_com_dados_da_0002_ate_a_atual(tmp_path):
    motor = _banco_na_versao(tmp_path, "0002")
    _povoar(motor)
    migrar(motor)
    with motor.connect() as c:
        assert c.execute(text("SELECT count(*) FROM ciclo")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM programa")).scalar() == 1
        assert c.execute(text("PRAGMA integrity_check")).scalar() == "ok"
        assert c.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(ciclo)"))}
        assert "processamento_publicado_id" in cols


def test_migracao_interrompida_se_recupera(tmp_path):
    """Banco deixado pela metade (tabela temporária e agregação já recriada) completa a 0003."""
    motor = _banco_na_versao(tmp_path, "0002")
    _povoar(motor)
    with motor.begin() as c:
        c.execute(text("CREATE TABLE _alembic_tmp_ciclo (id INTEGER)"))
    migrar(motor)
    migrar(motor)  # repetir não faz mal
    with motor.connect() as c:
        tabelas = {r[0] for r in c.execute(text("SELECT name FROM sqlite_master"))}
        assert "_alembic_tmp_ciclo" not in tabelas
        from alembic.script import ScriptDirectory

        from ods_core.banco.sessao import configuracao_alembic

        ultima = ScriptDirectory.from_config(configuracao_alembic("sqlite://")).get_current_head()
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == ultima
