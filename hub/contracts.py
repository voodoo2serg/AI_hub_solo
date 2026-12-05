"""Validated management inputs. No endpoint, role or paid-provider switches from a browser."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")

class WorkspaceSpec(Strict):
    local_only: bool=True
    external_enabled: bool=False
    paid_enabled: Literal[False]=False
    budget_minor: Literal[0]=0
    mode: Literal["local-only","free-only","adaptive","quality-priority","fixed-model"]="local-only"
    fixed_model: Literal["llama3.2:1b","llama3.2:3b","gemma4:e4b","google/gemma-4-31b-it:free","nvidia/nemotron-3.5-lightning:free"]="llama3.2:1b"
    context_tokens: Literal[1024]=1024
    output_tokens: Literal[48]=48
    thresholds: list[int]=Field(default_factory=lambda:[60,75,85,95,100],min_length=5,max_length=5)
    memory: bool=True
    default_agent_id: str | None=Field(default=None,pattern=r"^[0-9a-f-]{36}$")
    knowledge: bool=False
    enabled: bool=True
    @model_validator(mode="after")
    def valid(self):
        if self.thresholds!=sorted(set(self.thresholds)) or self.thresholds[0]<1 or self.thresholds[-1]!=100:
            raise ValueError("Invalid thresholds")
        from hub.openrouter import MODELS
        external=self.fixed_model in MODELS
        if external and (self.local_only or not self.external_enabled or self.mode!='free-only'):raise ValueError("Explicit free external mode required")
        if not external and (not self.local_only or self.external_enabled):raise ValueError("Local model policy required")
        return self

class AgentSpec(Strict):
    name: str=Field(min_length=1,max_length=80)
    kind: Literal["HELP","WRITER","BUILDER","DIAGNOSTIC","DIALOG","ASSISTANT"]="ASSISTANT"
    instructions: str=Field(min_length=1,max_length=300)
    model: Literal["llama3.2:1b","llama3.2:3b","gemma4:e4b","google/gemma-4-31b-it:free","nvidia/nemotron-3.5-lightning:free"]="llama3.2:1b"
    autonomy: Literal[1]=1
    tools: list[str]=Field(default_factory=list,max_length=0)
    knowledge: bool=False
    memory: bool=True

class Source(Strict):
    kind: Literal["manual","message","knowledge"]="manual"
    conversation_id: str | None=None
    seq: int | None=Field(default=None,ge=1)
    version_id: str | None=None

class MemoryProposal(Strict):
    text: str=Field(min_length=1,max_length=500)
    kind: Literal["fact","preference","decision","rule","lesson"]="fact"
    visibility: Literal["personal","workspace"]="personal"
    source: Source=Field(default_factory=Source)
    synthetic_confirmed: StrictBool=False

class Command(Strict):
    op: Literal["pilot.run","pilot.list","pilot.get","builder.list","builder.analyze","builder.create","builder.get","builder.edit","builder.simulate","builder.approve","builder.execute","builder.compensate","builder.cancel","status","settings.get","settings.save","models.list","agents.list","agents.save","agents.test","agents.publish","memory.list","memory.propose","memory.review","memory.approve","memory.reject","memory.supersede","memory.revoke","knowledge.list","knowledge.publish","knowledge.revoke","knowledge.search","files.list","files.revoke","files.reconcile","trace.get","history.export","history.search","summary.create","jobs.list","jobs.create","jobs.advance","jobs.cancel","connections.status","connections.save","connections.test"]
    id: str | None=None
    expected_revision: int | None=Field(default=None,ge=0,strict=True)
    data: dict=Field(default_factory=dict)

CAPS=frozenset({"builder.write","chat","history.export","memory.write","memory.review","knowledge.manage","hub.manage","inspect"})
DEFAULT_AGENT={"name":"Помощник","kind":"ASSISTANT","instructions":"Answer briefly in Russian.","model":"llama3.2:1b","autonomy":1,"tools":[],"knowledge":False,"memory":True}
