"""inventory_mixed_conditions

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-11-29 13:23:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow multiple condition rows per (room_id, requirement_id) while keeping uniqueness per condition."""
    with op.batch_alter_table('room_requirement_items', schema=None) as batch_op:
        batch_op.drop_constraint('uq_room_requirement_item', type_='unique')
        batch_op.create_unique_constraint(
            'uq_room_requirement_item_condition',
            ['room_id', 'requirement_id', 'condition'],
        )


def downgrade() -> None:
    with op.batch_alter_table('room_requirement_items', schema=None) as batch_op:
        batch_op.drop_constraint('uq_room_requirement_item_condition', type_='unique')
        batch_op.create_unique_constraint(
            'uq_room_requirement_item',
            ['room_id', 'requirement_id'],
        )
