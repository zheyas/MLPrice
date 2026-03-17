from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import models
import schemas
from database import get_db
from auth import get_current_user
from utils import get_product_current_price

router = APIRouter(prefix="/cart", tags=["cart"])

@router.get("/", response_model=schemas.CartOut)
def get_cart(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    cart = db.query(models.Cart).filter(models.Cart.user_id == current_user.id).first()
    if not cart:
        cart = models.Cart(user_id=current_user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)

    # Формируем ответ с деталями товаров
    items = []
    total = 0
    for item in cart.items:
        product = item.product
        current_price = get_product_current_price(product, db)
        product_out = schemas.ProductOut(
            id=product.id,
            name=product.name,
            slug=product.slug,
            description=product.description,
            base_price=product.base_price,
            stock=product.stock,
            category_id=product.category_id,
            image_url=product.image_url,
            rating=product.rating,
            reviews=product.reviews,
            sales=product.sales,
            created_at=product.created_at,
            updated_at=product.updated_at,
            current_price=current_price
        )
        items.append(schemas.CartItemOut(
            id=item.id,
            product=product_out,
            quantity=item.quantity,
            total_price=current_price * item.quantity
        ))
        total += current_price * item.quantity

    return schemas.CartOut(
        id=cart.id,
        items=items,
        total_amount=total,
        items_count=len(items)
    )


@router.post("/add")
def add_to_cart(
        item: schemas.CartItemCreate,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    cart = db.query(models.Cart).filter(models.Cart.user_id == current_user.id).first()
    if not cart:
        cart = models.Cart(user_id=current_user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)

    product = db.query(models.Product).filter(models.Product.id == item.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Проверяем, сколько уже в корзине
    cart_item = db.query(models.CartItem).filter(
        models.CartItem.cart_id == cart.id,
        models.CartItem.product_id == item.product_id
    ).first()

    current_quantity = cart_item.quantity if cart_item else 0
    total_requested = current_quantity + item.quantity

    if product.stock < total_requested:
        raise HTTPException(
            status_code=400,
            detail=f"Недостаточно товара. В наличии: {product.stock}, в корзине: {current_quantity}"
        )

    if cart_item:
        cart_item.quantity = total_requested
    else:
        cart_item = models.CartItem(
            cart_id=cart.id,
            product_id=item.product_id,
            quantity=item.quantity
        )
        db.add(cart_item)

    db.commit()
    return {"message": "Item added to cart", "available_stock": product.stock - total_requested}


@router.post("/remove")
def remove_from_cart(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    cart = db.query(models.Cart).filter(models.Cart.user_id == current_user.id).first()
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")

    cart_item = db.query(models.CartItem).filter(
        models.CartItem.cart_id == cart.id,
        models.CartItem.product_id == product_id
    ).first()

    if not cart_item:
        raise HTTPException(status_code=404, detail="Item not in cart")

    db.delete(cart_item)
    db.commit()
    return {"message": "Item removed from cart"}

@router.post("/update")
def update_cart_item(
    product_id: int,
    quantity: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if quantity < 0:
        raise HTTPException(status_code=400, detail="Quantity cannot be negative")

    cart = db.query(models.Cart).filter(models.Cart.user_id == current_user.id).first()
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")

    cart_item = db.query(models.CartItem).filter(
        models.CartItem.cart_id == cart.id,
        models.CartItem.product_id == product_id
    ).first()

    if quantity == 0:
        if cart_item:
            db.delete(cart_item)
    else:
        if cart_item:
            cart_item.quantity = quantity
        else:
            cart_item = models.CartItem(
                cart_id=cart.id,
                product_id=product_id,
                quantity=quantity
            )
            db.add(cart_item)

    db.commit()
    return {"message": "Cart updated"}

@router.delete("/clear")
def clear_cart(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    cart = db.query(models.Cart).filter(models.Cart.user_id == current_user.id).first()
    if cart:
        for item in cart.items:
            db.delete(item)
        db.commit()
    return {"message": "Cart cleared"}
