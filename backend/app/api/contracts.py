from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from typing import List

from backend.app.db.database import engine
from backend.app.db.models import Contract, ContractCreate, ContractUpdate, Transaction, User
from backend.app.api.auth import get_current_user

router = APIRouter()

_VALID_RHYTHM = {"monthly", "quarterly", "semiannual", "annual"}


def get_session():
    with Session(engine) as session:
        yield session


@router.get("", response_model=List[Contract])
def list_contracts(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return session.exec(
        select(Contract).where(Contract.user_id == current_user.id)
    ).all()


@router.post("", response_model=Contract)
def create_contract(
    data: ContractCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if not (data.name or "").strip():
        raise HTTPException(status_code=422, detail="Name fehlt.")
    if data.rhythm not in _VALID_RHYTHM:
        raise HTTPException(status_code=422, detail="Ungueltiger Rhythmus.")
    if data.amount_cents is None or data.amount_cents < 0:
        raise HTTPException(status_code=422, detail="Betrag ungueltig.")

    contract = Contract(**data.model_dump(), user_id=current_user.id)
    session.add(contract)
    session.commit()
    session.refresh(contract)
    return contract


@router.put("/{contract_id}", response_model=Contract)
def update_contract(
    contract_id: int,
    data: ContractUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    contract = session.exec(
        select(Contract).where(
            Contract.id == contract_id, Contract.user_id == current_user.id
        )
    ).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Vertrag nicht gefunden")

    updates = data.model_dump(exclude_unset=True)
    if "rhythm" in updates and updates["rhythm"] not in _VALID_RHYTHM:
        raise HTTPException(status_code=422, detail="Ungueltiger Rhythmus.")
    if "amount_cents" in updates and (updates["amount_cents"] is None or updates["amount_cents"] < 0):
        raise HTTPException(status_code=422, detail="Betrag ungueltig.")

    for key, value in updates.items():
        setattr(contract, key, value)

    session.add(contract)
    session.commit()
    session.refresh(contract)
    return contract


@router.delete("/{contract_id}")
def delete_contract(
    contract_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    contract = session.exec(
        select(Contract).where(
            Contract.id == contract_id, Contract.user_id == current_user.id
        )
    ).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Vertrag nicht gefunden")

    # Verknuepfte Buchungen loesen (kein DB-Fremdschluessel -> manuell auf NULL setzen).
    linked = session.exec(
        select(Transaction).where(
            Transaction.contract_id == contract_id,
            Transaction.user_id == current_user.id,
        )
    ).all()
    for tx in linked:
        tx.contract_id = None
        session.add(tx)

    session.delete(contract)
    session.commit()
    return {"status": "ok"}
