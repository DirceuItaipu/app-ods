"""resultado publicado na época (reprocessamento histórico)

Revisão: 0004
Anterior: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "resultado_historico" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "resultado_historico",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ciclo_id", sa.Integer(), sa.ForeignKey("ciclo.id"), nullable=False),
        sa.Column("nivel", sa.String(20), nullable=False),
        sa.Column("entidade", sa.String(500), nullable=False),
        sa.Column("linha", sa.Integer(), nullable=False),
        sa.Column("ods", sa.Integer(), nullable=False),
        sa.Column("rotulo", sa.String(20), nullable=False),
        sa.Column("fonte", sa.String(200), nullable=False),
        sa.UniqueConstraint("ciclo_id", "nivel", "entidade", "ods", "linha"),
    )


def downgrade() -> None:
    op.drop_table("resultado_historico")
