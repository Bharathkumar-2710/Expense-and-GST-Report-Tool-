from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..constants import STATE_BY_CODE
from ..database import get_db
from ..models import Party, User
from ..schemas import PartyCreate, PartyOut, PartyUpdate
from ..security import get_current_user

router = APIRouter(prefix="/api/parties", tags=["Customers & Suppliers"])


@router.get("", response_model=list[PartyOut])
def list_parties(
    party_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Party).filter(Party.business_id == current_user.business_id)
    if party_type in ("customer", "supplier"):
        q = q.filter(Party.party_type.in_([party_type, "both"]))
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Party.name.ilike(like)) | (Party.gstin.ilike(like)))
    return q.order_by(Party.name.asc()).all()


@router.post("", response_model=PartyOut, status_code=status.HTTP_201_CREATED)
def create_party(
    payload: PartyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    party = Party(
        business_id=current_user.business_id,
        name=payload.name.strip(),
        party_type=payload.party_type,
        gstin=payload.gstin,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        state=STATE_BY_CODE[payload.state_code],
        state_code=payload.state_code,
    )
    db.add(party)
    db.commit()
    db.refresh(party)
    return party


@router.put("/{party_id}", response_model=PartyOut)
def update_party(
    party_id: int,
    payload: PartyUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    party = db.query(Party).filter(Party.id == party_id, Party.business_id == current_user.business_id).first()
    if not party:
        raise HTTPException(status_code=404, detail="Customer/Supplier not found.")
    for field in ("name", "party_type", "gstin", "phone", "email", "address"):
        val = getattr(payload, field)
        if val is not None:
            setattr(party, field, val.strip() if isinstance(val, str) else val)
    if payload.state_code is not None:
        party.state_code = payload.state_code
        party.state = STATE_BY_CODE[payload.state_code]
    db.commit()
    db.refresh(party)
    return party


@router.delete("/{party_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_party(
    party_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    party = db.query(Party).filter(Party.id == party_id, Party.business_id == current_user.business_id).first()
    if not party:
        raise HTTPException(status_code=404, detail="Customer/Supplier not found.")
    db.delete(party)
    db.commit()
