"""add_event_id_to_alert_history

Revision ID: 7c3e1a9f4b20
Revises: 2a7c9e4d1b0f
Create Date: 2026-12-07 16:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7c3e1a9f4b20"
down_revision: Union[str, None] = "2a7c9e4d1b0f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "alert_history",
        sa.Column("event_id", sa.String(length=128), nullable=True),
    )
    op.alter_column(
        "alert_history",
        "value",
        existing_type=sa.Numeric(precision=12, scale=4),
        nullable=True,
    )
    op.alter_column(
        "alert_history",
        "threshold",
        existing_type=sa.Numeric(precision=12, scale=4),
        nullable=True,
    )
    op.create_index(
        op.f("ix_alert_history_event_id"),
        "alert_history",
        ["event_id"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_alert_history_device_id_event_id",
        "alert_history",
        ["device_id", "event_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_alert_history_device_id_event_id",
        "alert_history",
        type_="unique",
    )
    op.drop_index(op.f("ix_alert_history_event_id"), table_name="alert_history")
    op.alter_column(
        "alert_history",
        "threshold",
        existing_type=sa.Numeric(precision=12, scale=4),
        nullable=False,
    )
    op.alter_column(
        "alert_history",
        "value",
        existing_type=sa.Numeric(precision=12, scale=4),
        nullable=False,
    )
    op.drop_column("alert_history", "event_id")
