from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_manager
from app.models import Approval
from app.schemas import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalEditRequest,
    ApprovalOut,
)
from app.services import approvals as approval_service
from app.services.approvals import (
    ApprovalAlreadyDecided,
    ApprovalValidationError,
    serialize_approval,
)

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("", response_model=list[ApprovalOut])
def list_approvals(
    approval_status: Literal["pending", "approved", "rejected"] | None = Query(
        default=None, alias="status"
    ),
    db: Session = Depends(get_db),
    _: str = Depends(require_manager),
) -> list[ApprovalOut]:
    stmt = select(Approval).order_by(Approval.created_at.desc(), Approval.id.desc())
    if approval_status is not None:
        stmt = stmt.where(Approval.status == approval_status)
    return [serialize_approval(item) for item in db.scalars(stmt)]


@router.get("/{approval_id}", response_model=ApprovalOut)
def get_approval(
    approval_id: int, db: Session = Depends(get_db), _: str = Depends(require_manager)
) -> ApprovalOut:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found.")
    return serialize_approval(approval)


def _load_pending(db: Session, approval_id: int) -> Approval:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found.")
    if approval.status != "pending":
        raise HTTPException(
            status_code=409,
            detail=f"Approval #{approval_id} was already {approval.status}.",
        )
    return approval


def _resume(
    db: Session,
    approval: Approval,
    *,
    decision: str,
    payload: ApprovalDecisionRequest,
    edited_args: dict | None = None,
) -> ApprovalDecisionResponse:
    try:
        updated, reply = approval_service.resume_approval(
            db,
            approval,
            decision=decision,
            reviewer=payload.reviewer,
            note=payload.note,
            edited_args=edited_args,
        )
    except ApprovalAlreadyDecided as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ApprovalValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Failed to resume agent: {exc}") from exc
    return ApprovalDecisionResponse(approval=serialize_approval(updated), message=reply)


@router.post("/{approval_id}/approve", response_model=ApprovalDecisionResponse)
def approve_approval(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    _: str = Depends(require_manager),
) -> ApprovalDecisionResponse:
    approval = _load_pending(db, approval_id)
    return _resume(db, approval, decision="approve", payload=payload)


@router.post("/{approval_id}/edit", response_model=ApprovalDecisionResponse)
def edit_approval(
    approval_id: int,
    payload: ApprovalEditRequest,
    db: Session = Depends(get_db),
    _: str = Depends(require_manager),
) -> ApprovalDecisionResponse:
    approval = _load_pending(db, approval_id)
    edited_args: dict = {}
    if payload.ticket_id is not None:
        edited_args["ticket_id"] = payload.ticket_id
    if payload.justification is not None:
        edited_args["justification"] = payload.justification.strip()
    if not edited_args:
        raise HTTPException(status_code=422, detail="Provide a ticket_id or justification to edit.")
    return _resume(db, approval, decision="edit", payload=payload, edited_args=edited_args)


@router.post("/{approval_id}/reject", response_model=ApprovalDecisionResponse)
def reject_approval(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    _: str = Depends(require_manager),
) -> ApprovalDecisionResponse:
    approval = _load_pending(db, approval_id)
    return _resume(db, approval, decision="reject", payload=payload)
