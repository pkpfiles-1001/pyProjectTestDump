from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Approval, Customer
from app.schemas import (
    ApprovalOut,
    ChatHistoryOut,
    ChatRequest,
    ChatResponse,
    Citation,
    MessageOut,
)
from app.services import agent as agent_service
from app.services.approvals import serialize_approval, validate_replacement_args

router = APIRouter(prefix="/chat", tags=["Chat"])


def _citations(ctx: agent_service.SupportContext) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[tuple[str, int | None, str]] = set()
    for item in ctx.citations:
        key = (item.get("source", "policy"), item.get("page"), item.get("snippet", "")[:120])
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            Citation(
                source=item.get("source", "policy"),
                page=item.get("page"),
                snippet=item.get("snippet", ""),
                score=item.get("score"),
            )
        )
    return citations


@router.post("", response_model=ChatResponse)
def send_chat(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    customer = db.get(Customer, payload.customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found.")

    thread_id = payload.thread_id or f"cust-{customer.id}-{uuid4().hex[:10]}"
    if not agent_service.assert_thread_owner(thread_id, customer.id):
        raise HTTPException(
            status_code=403, detail="This conversation belongs to another customer."
        )

    ctx = agent_service.SupportContext(
        customer_id=customer.id,
        customer_name=customer.name,
        db=db,
    )
    config = agent_service.thread_config(thread_id)
    try:
        agent = agent_service.get_agent()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": payload.message}]},
            config,
            context=ctx,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent request failed: {exc}") from exc

    created: list[Approval] = []
    for _ in range(3):
        interrupts = agent_service.find_pending_interrupt(result)
        if not interrupts:
            break
        rejected_invalid = False
        for interrupt in interrupts:
            value = agent_service.get_interrupt_value(interrupt)
            if value.get("type") != "tool_approval" or value.get("name") != "approve_replacement":
                continue
            raw_args = value.get("args") or {}
            normalized, error = validate_replacement_args(
                db, customer.id, raw_args, check_status=True
            )
            if error:
                result = agent.invoke(
                    Command(
                        resume={
                            interrupt.id: {
                                "type": "reject",
                                "message": f"Invalid replacement proposal: {error}",
                            }
                        }
                    ),
                    config,
                    context=ctx,
                )
                rejected_invalid = True
                break
            approval = Approval(
                thread_id=thread_id,
                interrupt_id=interrupt.id,
                tool_call_id=value.get("tool_call_id"),
                ticket_id=normalized["ticket_id"],
                customer_id=customer.id,
                proposed_args=normalized,
                justification=normalized["justification"],
                evidence=[dict(item) for item in ctx.citations],
                status="pending",
            )
            db.add(approval)
            created.append(approval)
        if rejected_invalid:
            continue
        if created:
            break

    if created:
        db.commit()
        for approval in created:
            db.refresh(approval)
        first = serialize_approval(created[0])
        ticket_id = created[0].ticket_id
        return ChatResponse(
            thread_id=thread_id,
            reply=(
                f"I've prepared a replacement request for ticket #{ticket_id} and sent it to a "
                "support manager for review. I'll post the final outcome here once they decide."
            ),
            awaiting_approval=True,
            approval=first,
            citations=_citations(ctx),
        )

    messages = list(result.get("messages", []))
    reply = agent_service.last_assistant_text(messages)
    if not reply:
        reply = "I couldn't complete that request. Please try rephrasing it."
    return ChatResponse(
        thread_id=thread_id,
        reply=reply,
        awaiting_approval=False,
        citations=_citations(ctx),
    )


@router.get("/{thread_id}/history", response_model=ChatHistoryOut)
def chat_history(
    thread_id: str,
    customer_id: int = Query(...),
    db: Session = Depends(get_db),
) -> ChatHistoryOut:
    if not agent_service.assert_thread_owner(thread_id, customer_id):
        raise HTTPException(
            status_code=403, detail="This conversation belongs to another customer."
        )
    if db.get(Customer, customer_id) is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    try:
        raw_messages = agent_service.get_thread_messages(thread_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    messages: list[MessageOut] = []
    for message in raw_messages:
        if isinstance(message, HumanMessage):
            text = agent_service.message_text(message).strip()
            if text:
                messages.append(MessageOut(role="user", content=text))
        elif isinstance(message, AIMessage):
            text = agent_service.message_text(message).strip()
            if text:
                messages.append(MessageOut(role="assistant", content=text))

    latest = db.scalar(
        select(Approval)
        .where(Approval.thread_id == thread_id, Approval.customer_id == customer_id)
        .order_by(Approval.created_at.desc(), Approval.id.desc())
        .limit(1)
    )
    latest_out: ApprovalOut | None = serialize_approval(latest) if latest else None
    return ChatHistoryOut(thread_id=thread_id, messages=messages, latest_approval=latest_out)
