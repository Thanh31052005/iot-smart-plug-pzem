"""add_event_id_to_device_events

Revision ID: 2a7c9e4d1b0f
Revises: fb8b8b892861
Create Date: 2026-12-07 16:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "2a7c9e4d1b0f"
down_revision: Union[str, None] = "fb8b8b892861"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "device_events",
        sa.Column("event_id", sa.String(length=128), nullable=True),
    )
    op.create_index(
        op.f("ix_device_events_event_id"),
        "device_events",
        ["event_id"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_device_events_device_id_event_id",
        "device_events",
        ["device_id", "event_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_device_events_device_id_event_id",
        "device_events",
        type_="unique",
    )
    op.drop_index(op.f("ix_device_events_event_id"), table_name="device_events")
    op.drop_column("device_events", "event_id")
