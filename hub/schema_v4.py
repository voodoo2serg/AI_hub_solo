"""G4 diagnostic reports are immutable, owner-scoped evidence, never authority to activate."""
from sqlalchemy import Table, Column, String, Float, JSON
from sqlalchemy.dialects.postgresql import JSONB


def extend(meta):
    Table(
        "hub_pilot_slots", meta,
        Column("workspace", String(100), primary_key=True),
        Column("actor", String(150), primary_key=True),
        Column("scope", String(150), primary_key=True),
        Column("next_allowed", Float, nullable=False),
    )
    Table(
        "hub_pilot_reports", meta,
        Column("id", String(36), primary_key=True),
        Column("workspace", String(100), nullable=False, index=True),
        Column("scope", String(150), nullable=False),
        Column("actor", String(150), nullable=False),
        Column("created", Float, nullable=False),
        Column("report", JSON().with_variant(JSONB, "postgresql"), nullable=False),
        Column("hash", String(64), nullable=False),
    )
