from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Approval, Ticket


class TicketNotFoundError(Exception):
    pass


class TicketNotClosableError(Exception):
    pass


def close_customer_ticket(db: Session, customer_id: int, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or ticket.customer_id != customer_id:
        raise TicketNotFoundError
    if ticket.status == "closed":
        return ticket
    if ticket.status not in {"open", "in_progress"}:
        raise TicketNotClosableError(
            f"Ticket #{ticket.id} cannot be closed while its status is '{ticket.status}'."
        )
    pending_approval = db.scalar(
        select(Approval.id)
        .where(Approval.ticket_id == ticket.id, Approval.status == "pending")
        .limit(1)
    )
    if pending_approval is not None:
        raise TicketNotClosableError(
            f"Ticket #{ticket.id} has a pending replacement approval and cannot be closed."
        )

    ticket.status = "closed"
    db.commit()
    db.refresh(ticket)
    return ticket
