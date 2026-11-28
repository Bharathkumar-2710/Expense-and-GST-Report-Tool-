from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..constants import COMMON_HSN_PRESETS, EXPENSE_CATEGORIES, INDIAN_STATES, STATE_BY_CODE
from ..database import get_db
from ..models import Business, User
from ..schemas import (
    AuthResponse,
    BusinessOut,
    BusinessUpdate,
    LoginRequest,
    RegisterRequest,
    TeamInviteRequest,
    UserOut,
)
from ..security import (
    create_access_token,
    decrypt_text,
    encrypt_text,
    get_current_user,
    hash_password,
    require_owner,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth & Business"])


def _business_out(biz: Business) -> BusinessOut:
    return BusinessOut(
        id=biz.id,
        name=biz.name,
        gstin=biz.gstin,
        address=biz.address,
        state=biz.state,
        state_code=biz.state_code,
        phone=biz.phone,
        email=biz.email,
        invoice_prefix=biz.invoice_prefix,
        tax_notes=decrypt_text(biz.encrypted_tax_notes),
    )


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        business_id=user.business_id,
        created_at=user.created_at,
    )


@router.get("/metadata")
def get_reference_metadata():
    return {
        "states": INDIAN_STATES,
        "expense_categories": EXPENSE_CATEGORIES,
        "gst_rates": [0, 5, 12, 18, 28],
        "hsn_presets": COMMON_HSN_PRESETS,
    }


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register_business(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    biz = Business(
        name=payload.business_name.strip(),
        gstin=payload.gstin,
        address=payload.address.strip(),
        state=STATE_BY_CODE[payload.state_code],
        state_code=payload.state_code,
        phone=payload.phone,
        email=payload.email.lower(),
    )
    db.add(biz)
    db.flush()

    user = User(
        business_id=biz.id,
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role="owner",
    )
    db.add(user)
    db.commit()
    db.refresh(biz)
    db.refresh(user)

    token = create_access_token({"sub": str(user.id), "biz": biz.id, "role": user.role})
    return AuthResponse(access_token=token, user=_user_out(user), business=_business_out(biz))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated by the business owner.")

    biz = db.query(Business).filter(Business.id == user.business_id).first()
    token = create_access_token({"sub": str(user.id), "biz": biz.id, "role": user.role})
    return AuthResponse(access_token=token, user=_user_out(user), business=_business_out(biz))


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == current_user.business_id).first()
    return {"user": _user_out(current_user), "business": _business_out(biz)}


@router.put("/business", response_model=BusinessOut)
def update_business(
    payload: BusinessUpdate,
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == owner.business_id).first()
    if payload.name is not None:
        biz.name = payload.name.strip()
    if payload.gstin is not None:
        biz.gstin = payload.gstin
    if payload.address is not None:
        biz.address = payload.address.strip()
    if payload.state_code is not None:
        biz.state_code = payload.state_code
        biz.state = STATE_BY_CODE[payload.state_code]
    if payload.phone is not None:
        biz.phone = payload.phone
    if payload.email is not None:
        biz.email = payload.email.lower()
    if payload.invoice_prefix is not None:
        biz.invoice_prefix = payload.invoice_prefix.strip().upper()
    if payload.tax_notes is not None:
        biz.encrypted_tax_notes = encrypt_text(payload.tax_notes)

    db.commit()
    db.refresh(biz)
    return _business_out(biz)


@router.get("/team", response_model=list[UserOut])
def list_team(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    members = db.query(User).filter(User.business_id == current_user.business_id).order_by(User.created_at.asc()).all()
    return [_user_out(m) for m in members]


@router.post("/team", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def invite_team_member(
    payload: TeamInviteRequest,
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email is already registered.")
    member = User(
        business_id=owner.business_id,
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(member)
    db.commit()
    db.refresh(member)
    return _user_out(member)


@router.patch("/team/{member_id}/toggle", response_model=UserOut)
def toggle_team_member(
    member_id: int,
    owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    member = db.query(User).filter(User.id == member_id, User.business_id == owner.business_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Team member not found.")
    if member.id == owner.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own owner account.")
    member.is_active = not member.is_active
    db.commit()
    db.refresh(member)
    return _user_out(member)
