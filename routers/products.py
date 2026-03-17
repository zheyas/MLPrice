from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
import models
import schemas
from database import get_db
from utils import get_product_current_price

router = APIRouter(prefix="/products", tags=["products"])

@router.get("/", response_model=List[schemas.ProductOut])
def list_products(
    category: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(models.Product)

    if category and category != "all":
        query = query.join(models.Category).filter(models.Category.slug == category)

    if search:
        query = query.filter(models.Product.name.ilike(f"%{search}%"))

    products = query.all()

    # Добавляем текущую цену
    result = []
    for p in products:
        p_dict = {
            "id": p.id,
            "name": p.name,
            "slug": p.slug,
            "description": p.description,
            "base_price": p.base_price,
            "stock": p.stock,
            "category_id": p.category_id,
            "image_url": p.image_url,
            "rating": p.rating,
            "reviews": p.reviews,
            "sales": p.sales,
            "created_at": p.created_at,
            "updated_at": p.updated_at,
            "current_price": get_product_current_price(p, db)
        }
        result.append(schemas.ProductOut(**p_dict))

    return result

@router.get("/{product_id}", response_model=schemas.ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product_dict = {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "description": product.description,
        "base_price": product.base_price,
        "stock": product.stock,
        "category_id": product.category_id,
        "image_url": product.image_url,
        "emoji": product.emoji,
        "rating": product.rating,
        "reviews": product.reviews,
        "sales": product.sales,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "current_price": get_product_current_price(product, db)
    }
    return schemas.ProductOut(**product_dict)
