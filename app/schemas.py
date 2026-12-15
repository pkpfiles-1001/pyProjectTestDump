from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

TicketStatus = Literal["open", "in_progress", "replacement_approved", "resolved", "closed"]


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    phone: str | None
    created_at: datetime
    updated_at: datetime


class TicketCreate(BaseModel):
    customer_id: int
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=5000)


class TicketCloseRequest(BaseModel):
    customer_id: int = Field(ge=1)


class TicketUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=5000)
    status: TicketStatus | None = None


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    subject: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime


class Citation(BaseModel):
    source: str
    page: int | None = None
    snippet: str
    score: float | None = None


class ChatRequest(BaseModel):
    customer_id: int
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = Field(default=None, max_length=160)


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    thread_id: str
    interrupt_id: str
    ticket_id: int
    customer_id: int
    proposed_args: dict[str, Any]
    justification: str
    evidence: list[Any]
    status: str
    decision: str | None
    reviewer: str | None
    decision_note: str | None
    edited_args: dict[str, Any] | None
    resolution_message: str | None
    created_at: datetime
    decided_at: datetime | None
    customer_name: str | None = None
    ticket_subject: str | None = None
    ticket_status: str | None = None


class ChatResponse(BaseModel):
    thread_id: str
    reply: str
    awaiting_approval: bool = False
    approval: ApprovalOut | None = None
    citations: list[Citation] = Field(default_factory=list)


class MessageOut(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatHistoryOut(BaseModel):
    thread_id: str
    messages: list[MessageOut]
    latest_approval: ApprovalOut | None = None


class ApprovalDecisionRequest(BaseModel):
    reviewer: str = Field(default="Manager", min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class ApprovalEditRequest(ApprovalDecisionRequest):
    ticket_id: int | None = Field(default=None, ge=1)
    justification: str | None = Field(default=None, min_length=3, max_length=2000)


class ApprovalDecisionResponse(BaseModel):
    approval: ApprovalOut
    message: str


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    stored_path: str
    chunk_count: int
    uploaded_at: datetime


class HealthOut(BaseModel):
    status: str
    llm_configured: bool
    documents: int


class ManagerVerifyOut(BaseModel):
    ok: bool
    manager: str
