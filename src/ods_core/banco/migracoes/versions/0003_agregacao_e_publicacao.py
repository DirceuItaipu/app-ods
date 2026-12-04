"""agregação por unidade (inclui organização) e processamento publicado

Revisão: 0003
Anterior: 0002

Sem recriar a tabela ``ciclo`` (no SQLite, recriar uma tabela referenciada por outras
falha com as chaves estrangeiras ligadas). Segura para repetir: completa execuções
interrompidas.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _colunas(tabela: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(tabela)}


def upgrade() -> None:
    bind = op.get_bind()
    dialeto = bind.dialect.name
    op.execute("DROP TABLE IF EXISTS _alembic_tmp_ciclo")

    # A tabela antiga nunca recebeu dados (a agregação chega nesta versão).
    if "id" not in _colunas("resultado_unidade"):
        op.drop_table("resultado_unidade")
        op.create_table(
            "resultado_unidade",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "processamento_id", sa.Integer(), sa.ForeignKey("processamento.id"), nullable=False
            ),
            sa.Column("unidade_id", sa.Integer(), sa.ForeignKey("unidade.id"), nullable=True),
            sa.Column("ods", sa.Integer(), nullable=False),
            sa.Column("metodo", sa.String(30), nullable=False),
            sa.Column("n_filhos", sa.Integer(), nullable=False),
            sa.Column("grupo", sa.Integer(), nullable=True),
            sa.Column("categoria", sa.String(20), nullable=False),
            sa.Column("rotulo_auto", sa.String(20), nullable=False),
            sa.Column("regra", sa.String(40), nullable=False),
            sa.Column("rotulo_final", sa.String(20), nullable=True),
            sa.Column("justificativa", sa.Text(), nullable=True),
            sa.Column("revisado_por", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=True),
            sa.Column("revisado_em", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("processamento_id", "unidade_id", "ods", "metodo"),
        )

    if "processamento_publicado_id" not in _colunas("ciclo"):
        if dialeto == "sqlite":
            op.execute(
                "ALTER TABLE ciclo ADD COLUMN processamento_publicado_id INTEGER "
                "REFERENCES processamento (id)"
            )
        else:
            op.add_column(
                "ciclo", sa.Column("processamento_publicado_id", sa.Integer(), nullable=True)
            )
            op.create_foreign_key(
                "fk_ciclo_publicado",
                "ciclo",
                "processamento",
                ["processamento_publicado_id"],
                ["id"],
            )


def downgrade() -> None:
    raise NotImplementedError("Para voltar à versão 0002, restaure um backup do banco.")
