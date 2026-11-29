"""attendance_and_mess_override_windows

Revision ID: a1b2c3d4e5f6
Revises: 42507ce4a2a7
Create Date: 2026-09-12 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '42507ce4a2a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('extra_attendance_windows', schema=None) as batch_op:
        batch_op.add_column(sa.Column('start_time', sa.Time(), nullable=True))
        batch_op.add_column(sa.Column('end_time', sa.Time(), nullable=True))

    op.create_table(
        'mess_override_windows',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('meal_id', sa.Integer(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('start_time', sa.Time(), nullable=True),
        sa.Column('end_time', sa.Time(), nullable=True),
        sa.Column('reason', sa.String(length=255), nullable=True),
        sa.Column('enabled_by', sa.Integer(), nullable=True),
        sa.Column('enabled_at', sa.DateTime(), nullable=True),
        sa.Column('disabled_at', sa.DateTime(), nullable=True),
        sa.Column('hostel_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['enabled_by'], ['admins.id']),
        sa.ForeignKeyConstraint(['hostel_id'], ['hostels.id']),
        sa.ForeignKeyConstraint(['meal_id'], ['mess_meals.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('mess_override_windows', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mess_override_windows_hostel_id'), ['hostel_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_mess_override_windows_meal_id'), ['meal_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('mess_override_windows', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mess_override_windows_meal_id'))
        batch_op.drop_index(batch_op.f('ix_mess_override_windows_hostel_id'))

    op.drop_table('mess_override_windows')

    with op.batch_alter_table('extra_attendance_windows', schema=None) as batch_op:
        batch_op.drop_column('end_time')
        batch_op.drop_column('start_time')
