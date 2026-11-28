from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Product, User
from ..schemas import ProductCreate, ProductOut, ProductUpdate
from ..security import get_current_user

router = APIRouter(prefix="/api/products", tags=["Products & Services"])


@router.get("", response_model=list[ProductOut])
def list_products(
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Product).filter(Product.business_id == current_user.business_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Product.name.ilike(like)) | (Product.hsn_sac.ilike(like)))
    return q.order_by(Product.name.asc()).all()


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = Product(
        business_id=current_user.business_id,
        name=payload.name.strip(),
        item_type=payload.item_type,
        hsn_sac=payload.hsn_sac.strip(),
        unit=payload.unit.strip().upper(),
        price=round(payload.price, 2),
        gst_rate=payload.gst_rate,
        description=payload.description,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.put("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter(Product.id == product_id, Product.business_id == current_user.business_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product/Service not found.")
    for field in ("name", "item_type", "hsn_sac", "unit", "price", "gst_rate", "description"):
        val = getattr(payload, field)
        if val is not None:
            setattr(product, field, val)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter(Product.id == product_id, Product.business_id == current_user.business_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product/Service not found.")
    db.delete(product)
    db.commit()
