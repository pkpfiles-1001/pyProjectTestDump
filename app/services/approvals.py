from typing import Any

from langgraph.types import Command
from sqlalchemy.orm import Session

from app.models import Approval, Ticket, utcnow
from app.schemas import ApprovalOut
from app.services import agent as agent_service


class ApprovalError(Exception):
    pass


class ApprovalAlreadyDecided(ApprovalError):
    pass


class ApprovalValidationError(ApprovalError):
    pass


def serialize_approval(approval: Approval) -> ApprovalOut:
    out = ApprovalOut.model_validate(approval)
    if approval.customer is not None:
        out.customer_name = approval.customer.name
    if approval.ticket is not None:
        out.ticket_subject = approval.ticket.subject
        out.ticket_status = approval.ticket.status
    return out


def validate_replacement_args(
    db: Session,
    expected_customer_id: int,
    args: dict[str, Any],
    *,
    check_status: bool = True,
) -> tuple[dict[str, Any], str | None]:
    """Validate approve_replacement arguments. Returns (normalized_args, error)."""
    try:
        ticket_id = int(args.get("ticket_id"))
        customer_id = int(args.get("customer_id"))
    except (TypeError, ValueError):
        return {}, "ticket_id and customer_id must be integers."
    justification = str(args.get("justification") or "").strip()
    if not justification:
        return {}, "A justification is required."
    if customer_id != expected_customer_id:
        return {}, "customer_id does not match the current customer."
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or ticket.customer_id != expected_customer_id:
        return {}, f"Ticket {ticket_id} was not found for the current customer."
    if check_status and ticket.status == "replacement_approved":
        return {}, f"Ticket {ticket_id} already has an approved replacement."
    normalized = {
        "ticket_id": ticket_id,
        "customer_id": customer_id,
        "justification": justification,
    }
    return normalized, None


def resume_approval(
    db: Session,
    approval: Approval,
    *,
    decision: str,
    reviewer: str,
    note: str | None = None,
    edited_args: dict[str, Any] | None = None,
) -> tuple[Approval, str]:
    if approval.status != "pending":
        raise ApprovalAlreadyDecided(
            f"Approval #{approval.id} was already {approval.status}; "
            "duplicate decisions are rejected."
        )
    if decision not in {"approve", "edit", "reject"}:
        raise ApprovalValidationError("decision must be approve, edit or reject.")

    final_args: dict[str, Any] | None = None
    if decision in {"approve", "edit"}:
        candidate = dict(approval.proposed_args)
        if decision == "edit":
            if not edited_args:
                raise ApprovalValidationError("Edited arguments are required.")
            candidate.update(edited_args)
        normalized, error = validate_replacement_args(
            db, approval.customer_id, candidate, check_status=True
        )
        if error:
            raise ApprovalValidationError(error)
        final_args = normalized

    if decision == "approve":
        resume_payload: dict[str, Any] = {"type": "approve"}
    elif decision == "edit":
        resume_payload = {
            "type": "edit",
            "edited_action": {"name": "approve_replacement", "args": final_args},
        }
    else:
        reason = (note or "").strip() or "Rejected by support manager."
        resume_payload = {"type": "reject", "message": reason}

    customer_name = approval.customer.name if approval.customer is not None else "Customer"
    ctx = agent_service.SupportContext(
        customer_id=approval.customer_id,
        customer_name=customer_name,
        db=db,
    )
    agent = agent_service.get_agent()
    config = agent_service.thread_config(approval.thread_id)
    result = agent.invoke(
        Command(resume={approval.interrupt_id: resume_payload}),
        config,
        context=ctx,
    )
    messages = list(result.get("messages", []))
    reply = agent_service.last_assistant_text(messages)
    if not reply:
        if decision == "reject":
            reply = "The replacement request was reviewed and not approved."
        else:
            reply = f"Replacement approved for ticket #{approval.ticket_id}."

    approval.status = "rejected" if decision == "reject" else "approved"
    approval.decision = decision
    approval.reviewer = reviewer.strip() or "Manager"
    approval.decision_note = (note or "").strip() or None
    approval.edited_args = final_args if decision == "edit" else None
    approval.resolution_message = reply
    approval.decided_at = utcnow()
    db.commit()
    db.refresh(approval)
    return approval, reply
