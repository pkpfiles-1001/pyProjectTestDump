from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Customer, Ticket
from app.schemas import TicketCloseRequest, TicketCreate, TicketOut, TicketStatus, TicketUpdate
from app.services.tickets import (
    TicketNotClosableError,
    TicketNotFoundError,
    close_customer_ticket,
)

router = APIRouter(prefix="/tickets", tags=["Tickets"])


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db)) -> Ticket:
    if db.get(Customer, payload.customer_id) is None:
        raise HTTPException(status_code=404, detail="Customer not found.")
    ticket = Ticket(
        customer_id=payload.customer_id,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get("", response_model=list[TicketOut])
def list_tickets(
    customer_id: int | None = Query(default=None),
    ticket_status: TicketStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    stmt = select(Ticket).order_by(Ticket.created_at.desc(), Ticket.id.desc())
    if customer_id is not None:
        stmt = stmt.where(Ticket.customer_id == customer_id)
    if ticket_status is not None:
        stmt = stmt.where(Ticket.status == ticket_status)
    return list(db.scalars(stmt))


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return ticket


@router.post("/{ticket_id}/close", response_model=TicketOut)
def close_ticket(
    ticket_id: int, payload: TicketCloseRequest, db: Session = Depends(get_db)
) -> Ticket:
    try:
        return close_customer_ticket(db, payload.customer_id, ticket_id)
    except TicketNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Ticket not found for this customer.") from exc
    except TicketNotClosableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: int, payload: TicketUpdate, db: Session = Depends(get_db)
) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    data = payload.model_dump(exclude_unset=True)
    if data.get("subject") is not None:
        ticket.subject = data["subject"].strip()
    if data.get("description") is not None:
        ticket.description = data["description"].strip()
    if data.get("status") is not None:
        ticket.status = data["status"]
    db.commit()
    db.refresh(ticket)
    return ticket


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ticket(ticket_id: int, db: Session = Depends(get_db)) -> Response:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    db.delete(ticket)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
