"""Ambiente do Alembic: usa a conexão recebida (``migrar``) ou o endereço configurado."""

from alembic import context

from ods_core.banco.modelos import Base
from ods_core.banco.sessao import criar_motor

config = context.config
metadata = Base.metadata


def executar() -> None:
    conexao = config.attributes.get("connection")
    if conexao is not None:
        context.configure(
            connection=conexao,
            target_metadata=metadata,
            render_as_batch=True,
            transactional_ddl=True,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return
    motor = criar_motor(config.get_main_option("sqlalchemy.url"))
    with motor.begin() as c:
        context.configure(
            connection=c,
            target_metadata=metadata,
            render_as_batch=True,
            transactional_ddl=True,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


executar()
