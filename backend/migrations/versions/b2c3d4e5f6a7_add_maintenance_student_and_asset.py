"""add_maintenance_student_and_asset

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-09-16 21:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('maintenance_requests', schema=None) as batch_op:
        batch_op.add_column(sa.Column('student_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('asset_name', sa.String(length=120), nullable=True))
        batch_op.create_foreign_key('fk_maintenance_student_id', 'students', ['student_id'], ['id'])
        batch_op.create_index(batch_op.f('ix_maintenance_requests_student_id'), ['student_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('maintenance_requests', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_maintenance_requests_student_id'))
        batch_op.drop_constraint('fk_maintenance_student_id', type_='foreignkey')
        batch_op.drop_column('asset_name')
        batch_op.drop_column('student_id')
