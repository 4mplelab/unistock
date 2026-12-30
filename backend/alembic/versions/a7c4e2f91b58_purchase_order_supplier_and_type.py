"""purchase_orders: amount, supplier, supplier_order_no, purchase_type

Revision ID: a7c4e2f91b58
Revises: e5d1b9c47a36
Create Date: 2026-12-31 01:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'a7c4e2f91b58'
down_revision: Union[str, None] = 'e5d1b9c47a36'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('purchase_orders', sa.Column('amount', sa.Integer(), nullable=True))
    op.add_column('purchase_orders', sa.Column('supplier', sa.String(length=100), nullable=True))
    op.add_column('purchase_orders', sa.Column('supplier_order_no', sa.String(length=100), nullable=True))
    op.add_column('purchase_orders', sa.Column('purchase_type', sa.String(length=20), nullable=True))
    # 既存の発注は、今のBOM(中間品の材料を含む)に入っている部品なら仕入、それ以外は試作とする
    op.execute(
        """
        WITH RECURSIVE bom_assemblies(id) AS (
            SELECT assembly_id FROM bom_items WHERE assembly_id IS NOT NULL
            UNION
            SELECT ai.material_assembly_id
            FROM assembly_items ai JOIN bom_assemblies ba ON ai.assembly_id = ba.id
            WHERE ai.material_assembly_id IS NOT NULL
        ), bom_parts(id) AS (
            SELECT part_id FROM bom_items WHERE part_id IS NOT NULL
            UNION
            SELECT ai.material_part_id
            FROM assembly_items ai JOIN bom_assemblies ba ON ai.assembly_id = ba.id
            WHERE ai.material_part_id IS NOT NULL
        )
        UPDATE purchase_orders
        SET purchase_type = CASE
            WHEN part_id IN (SELECT id FROM bom_parts) THEN 'stock' ELSE 'prototype' END
        """
    )
    op.alter_column('purchase_orders', 'purchase_type', nullable=False)
    op.create_check_constraint(
        'ck_purchase_orders_purchase_type', 'purchase_orders', "purchase_type IN ('stock', 'prototype')"
    )
    op.create_check_constraint('ck_purchase_orders_amount', 'purchase_orders', 'amount IS NULL OR amount >= 0')
    op.create_index(
        'ix_purchase_orders_unique_supplier_order',
        'purchase_orders',
        ['supplier', 'supplier_order_no', 'part_id'],
        unique=True,
        postgresql_where=sa.text('supplier IS NOT NULL AND supplier_order_no IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index('ix_purchase_orders_unique_supplier_order', table_name='purchase_orders')
    op.drop_constraint('ck_purchase_orders_amount', 'purchase_orders', type_='check')
    op.drop_constraint('ck_purchase_orders_purchase_type', 'purchase_orders', type_='check')
    op.drop_column('purchase_orders', 'purchase_type')
    op.drop_column('purchase_orders', 'supplier_order_no')
    op.drop_column('purchase_orders', 'supplier')
    op.drop_column('purchase_orders', 'amount')
