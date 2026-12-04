"""Additive G5 records. Published authoring requests are insert-only."""
from sqlalchemy import Table, Column as C, String as S, Float as F, ForeignKey as FK, JSON
from sqlalchemy.dialects.postgresql import JSONB


def extend(meta):
    Table('hub_worker_health',meta,
          C('id',S(40),primary_key=True),C('seen',F,nullable=False),
          C('state',S(30),nullable=False))
    Table('hub_authoring_requests', meta,
          C('job_id', FK('hub_jobs.id'), primary_key=True),
          C('workspace', S(100), nullable=False, index=True),
          C('scope', S(150), nullable=False), C('actor', S(150), nullable=False),
          C('spec', JSON().with_variant(JSONB, 'postgresql'), nullable=False),
          C('hash', S(64), nullable=False), C('created', F, nullable=False))
