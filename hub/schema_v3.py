"""G3 is additive. Published snapshots and decisions are append-only."""
from sqlalchemy import Table,Column as C,String as S,Integer as I,Float as F,ForeignKey as FK,UniqueConstraint as U,JSON
from sqlalchemy.dialects.postgresql import JSONB
def extend(meta):
    J=JSON().with_variant(JSONB,"postgresql")
    def t(name,*cols):return Table("hub_"+name,meta,*cols)
    t("builder_items",C("id",S(36),primary_key=True),C("workspace",S(100),nullable=False,index=True),C("scope",S(150),nullable=False),C("actor",S(150),nullable=False),C("conversation_id",FK("hub_conversations.id"),nullable=False),C("revision",I,nullable=False),C("state",S(30),nullable=False),C("epoch",I,nullable=False),C("created",F,nullable=False))
    t("builder_versions",C("id",S(36),primary_key=True),C("item_id",FK("hub_builder_items.id"),nullable=False),C("revision",I,nullable=False),C("spec",J,nullable=False),C("hash",S(64),nullable=False),C("generation_jobs",J,nullable=False),C("created",F,nullable=False),U("item_id","revision"))
    t("builder_decisions",C("id",S(36),primary_key=True),C("item_id",FK("hub_builder_items.id"),nullable=False),C("revision",I,nullable=False),C("plan_hash",S(64),nullable=False),C("action",S(30),nullable=False),C("actor",S(150),nullable=False),C("evidence",J,nullable=False),C("created",F,nullable=False))
    t("builder_effects",C("id",S(36),primary_key=True),C("item_id",FK("hub_builder_items.id"),nullable=False),C("revision",I,nullable=False),C("service",S(20),nullable=False),C("operation_key",S(100),nullable=False,unique=True),C("state",S(30),nullable=False),C("lease_until",F,nullable=False),C("receipt",J),C("created",F,nullable=False),U("item_id","revision","service"))
