from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from typing import List, Optional
from pydantic import BaseModel
from backend.app.db.database import engine
from backend.app.db.models import (
    Account,
    AccountCreate,
    User,
    Transaction,
    BalanceAdjustment,
    BalanceAdjustmentCreate,
)
from backend.app.api.auth import get_current_user # <--- DAS IST NEU!

router = APIRouter()

def get_session():
    with Session(engine) as session:
        yield session


class AccountUpdate(BaseModel):
    name: Optional[str] = None
    currency: Optional[str] = None
    opening_balance: Optional[float] = None

@router.post("/", response_model=Account)
def create_account(account: AccountCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    # Wir nehmen die Daten vom Frontend...
    new_account = Account.from_orm(account)
    # ...und stempeln deinen Namen drauf!
    new_account.user_id = current_user.id 
    session.add(new_account)
    session.commit()
    session.refresh(new_account)
    return new_account

@router.get("/", response_model=List[Account])
def read_accounts(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    # Zeige NUR Konten, die MIR gehören
    statement = select(Account).where(Account.user_id == current_user.id)
    return session.exec(statement).all()


@router.put("/{account_id}", response_model=Account)
def update_account(
    account_id: int,
    data: AccountUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    account = session.exec(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")

    if data.name is not None:
        account.name = data.name
    if data.currency is not None:
        account.currency = data.currency
    if data.opening_balance is not None:
        account.opening_balance = data.opening_balance

    session.add(account)
    session.commit()
    session.refresh(account)
    return account


@router.delete("/{account_id}")
def delete_account(
    account_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    account = session.exec(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")

    # Zugehörige Buchungen zuerst löschen – SQLite erzwingt FK-Cascades nicht
    # zuverlässig, deshalb machen wir es hier explizit (funktioniert auf SQLite & Postgres).
    related_tx = session.exec(
        select(Transaction).where(
            Transaction.account_id == account_id,
            Transaction.user_id == current_user.id,
        )
    ).all()
    for tx in related_tx:
        session.delete(tx)

    # Saldo-Korrekturen des Kontos ebenfalls explizit entfernen (wie oben: SQLite
    # erzwingt FK-Cascades nicht zuverlaessig).
    related_adj = session.exec(
        select(BalanceAdjustment).where(
            BalanceAdjustment.account_id == account_id,
            BalanceAdjustment.user_id == current_user.id,
        )
    ).all()
    for adj in related_adj:
        session.delete(adj)

    session.delete(account)
    session.commit()
    return {"status": "ok", "message": "Konto und zugehörige Buchungen gelöscht"}


# ==========================================
# SALDO-KORREKTUREN (Bank-Abgleich)
# Keine Buchungen: nur fuer Kontostand + Kurven, nicht fuer Cashflow/Analyse/Budgets.
# ==========================================

def _owned_account_or_404(account_id: int, session: Session, current_user: User) -> Account:
    account = session.exec(
        select(Account).where(Account.id == account_id, Account.user_id == current_user.id)
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Konto nicht gefunden")
    return account


@router.get("/{account_id}/adjustments", response_model=List[BalanceAdjustment])
def read_adjustments(
    account_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    _owned_account_or_404(account_id, session, current_user)
    statement = select(BalanceAdjustment).where(
        BalanceAdjustment.account_id == account_id,
        BalanceAdjustment.user_id == current_user.id,
    )
    return session.exec(statement).all()


@router.post("/{account_id}/adjustments", response_model=BalanceAdjustment)
def create_adjustment(
    account_id: int,
    data: BalanceAdjustmentCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    _owned_account_or_404(account_id, session, current_user)
    adj = BalanceAdjustment.from_orm(data)
    adj.account_id = account_id
    adj.user_id = current_user.id
    session.add(adj)
    session.commit()
    session.refresh(adj)
    return adj


@router.delete("/{account_id}/adjustments/{adjustment_id}")
def delete_adjustment(
    account_id: int,
    adjustment_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    adj = session.exec(
        select(BalanceAdjustment).where(
            BalanceAdjustment.id == adjustment_id,
            BalanceAdjustment.account_id == account_id,
            BalanceAdjustment.user_id == current_user.id,
        )
    ).first()
    if not adj:
        raise HTTPException(status_code=404, detail="Korrektur nicht gefunden")
    session.delete(adj)
    session.commit()
    return {"status": "ok", "message": "Korrektur gelöscht"}