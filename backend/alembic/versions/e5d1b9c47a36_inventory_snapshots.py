"""inventory_snapshots

Revision ID: e5d1b9c47a36
Revises: c3a8f1e6d204
Create Date: 2026-12-31 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = 'e5d1b9c47a36'
down_revision: Union[str, None] = 'c3a8f1e6d204'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'inventory_snapshots',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('snapshot_date', sa.Date(), nullable=False),
        sa.Column('taken_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('snapshot_date'),
    )
    op.create_table(
        'inventory_snapshot_items',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('snapshot_id', sa.Integer(), nullable=False),
        sa.Column('item_type', sa.String(length=10), nullable=False),
        sa.Column('item_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('sku', sa.String(length=100), nullable=True),
        sa.Column('group', sa.String(length=100), nullable=True),
        sa.Column('colors', postgresql.ARRAY(sa.String(length=50)), nullable=True),
        sa.Column('stock', sa.Integer(), nullable=False),
        sa.Column('reserved', sa.Integer(), nullable=False),
        sa.Column('unit_cost', sa.Integer(), nullable=True),
        sa.CheckConstraint("item_type IN ('part', 'assembly')", name='ck_inventory_snapshot_items_item_type'),
        sa.ForeignKeyConstraint(['snapshot_id'], ['inventory_snapshots.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_inventory_snapshot_items_snapshot_id'), 'inventory_snapshot_items', ['snapshot_id']
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_inventory_snapshot_items_snapshot_id'), table_name='inventory_snapshot_items')
    op.drop_table('inventory_snapshot_items')
    op.drop_table('inventory_snapshots')
