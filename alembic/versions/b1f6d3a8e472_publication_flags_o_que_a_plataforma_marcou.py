"""publication_flags: o que a plataforma marcou num post que ja foi ao ar

Etapa 7.11 (docs/PLANO-DA-PLATAFORMA.md). A "reclamacao" e o "strike" da saude
das contas: o coletor de metricas pergunta ao YouTube o estado de cada video
junto com os numeros, e o video recusado, apagado ou que sumiu vira uma linha
aqui -- e um aviso no celular, uma vez.

Tabela nova, e nao colunas em `publications`, pela regra da Fase 7: o
`create_all` do boot nao acrescenta coluna a tabela que ja existe.

Revision ID: b1f6d3a8e472
Revises: d9e3a7c1f5b8
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b1f6d3a8e472'
down_revision: Union[str, Sequence[str], None] = 'd9e3a7c1f5b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('publication_flags',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('publication_id', sa.String(length=36), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('reason', sa.String(length=64), nullable=True),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('seen_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
    sa.Column('cleared_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tenant_id', sa.String(length=36), nullable=False),
    sa.CheckConstraint("kind in ('recusado', 'apagado', 'falhou', 'sumiu')", name='ck_publication_flags_kind'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name='fk_publication_flags_tenant', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id', 'publication_id'], ['publications.tenant_id', 'publications.id'], name='fk_publication_flags_publication', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'publication_id', name='uq_publication_flags_tenant_publication')
    )
    with op.batch_alter_table('publication_flags', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_publication_flags_tenant_id'), ['tenant_id'], unique=False)
        batch_op.create_index('ix_publication_flags_tenant_id_id', ['tenant_id', 'id'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('publication_flags', schema=None) as batch_op:
        batch_op.drop_index('ix_publication_flags_tenant_id_id')
        batch_op.drop_index(batch_op.f('ix_publication_flags_tenant_id'))
    op.drop_table('publication_flags')
