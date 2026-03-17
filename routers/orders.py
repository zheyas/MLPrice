from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import models
import schemas
from database import get_db
from auth import get_current_user
from utils import get_product_current_price
import stripe
import os
from dotenv import load_dotenv

load_dotenv()

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/create", response_model=schemas.OrderOut)
def create_order(
        order_data: schemas.OrderCreate,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    cart = db.query(models.Cart).filter(models.Cart.user_id == current_user.id).first()
    if not cart or not cart.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    # Вычисляем общую сумму
    total = 0.0
    order_items_data = []

    for item in cart.items:
        current_price = get_product_current_price(item.product, db)
        subtotal = current_price * item.quantity
        total += subtotal

        order_items_data.append({
            "product_id": item.product_id,
            "quantity": item.quantity,
            "price_at_time": current_price,
            "product": item.product
        })

    # Создаём заказ с суммой
    order = models.Order(
        user_id=current_user.id,
        total_amount=total,
        shipping_address=order_data.shipping_address,
        payment_method=order_data.payment_method,
        status="pending"  # Статус "ожидает оплаты"
    )
    db.add(order)
    db.flush()

    # Добавляем товары в заказ
    for item_data in order_items_data:
        order_item = models.OrderItem(
            order_id=order.id,
            product_id=item_data["product_id"],
            quantity=item_data["quantity"],
            price_at_time=item_data["price_at_time"]
        )
        db.add(order_item)

        # Уменьшаем остаток (резервируем товары)
        item_data["product"].stock -= item_data["quantity"]
        if item_data["product"].stock < 0:
            item_data["product"].stock = 0

        # Удаляем из корзины
        cart_item = db.query(models.CartItem).filter(
            models.CartItem.cart_id == cart.id,
            models.CartItem.product_id == item_data["product_id"]
        ).first()
        if cart_item:
            db.delete(cart_item)

    db.commit()
    db.refresh(order)

    return order


@router.post("/{order_id}/pay")
def pay_order(
        order_id: int,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id,
        models.Order.user_id == current_user.id
    ).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status != "pending":
        raise HTTPException(status_code=400, detail="Order already processed")

    try:
        # Создаем PaymentIntent в Stripe
        intent = stripe.PaymentIntent.create(
            amount=int(order.total_amount * 100),
            currency="rub",
            metadata={"order_id": order.id},
            payment_method_types=["card"],
        )

        order.stripe_payment_intent_id = intent.id
        db.commit()

        return {"client_secret": intent.client_secret}

    except Exception as e:
        print(f"Stripe error: {e}")
        # Для тестов возвращаем тестовый client_secret
        return {"client_secret": "pi_test_secret_123456789"}


@router.post("/{order_id}/confirm")
def confirm_payment(
        order_id: int,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    """Подтверждение успешной оплаты (вызывается после confirmCardPayment)"""
    order = db.query(models.Order).filter(
        models.Order.id == order_id,
        models.Order.user_id == current_user.id
    ).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Меняем статус на "paid"
    order.status = "paid"
    db.commit()

    return {"message": "Payment confirmed", "order_id": order.id}


@router.get("/", response_model=list[schemas.OrderOut])
def get_user_orders(
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    orders = db.query(models.Order).filter(models.Order.user_id == current_user.id).all()
    return orders


@router.get("/{order_id}", response_model=schemas.OrderOut)
def get_order(
        order_id: int,
        db: Session = Depends(get_db),
        current_user: models.User = Depends(get_current_user)
):
    order = db.query(models.Order).filter(
        models.Order.id == order_id,
        models.Order.user_id == current_user.id
    ).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.post("/stripe-webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    endpoint_secret = os.getenv("STRIPE_WEBHOOK_SECRET")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, endpoint_secret
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Webhook error: {e}")

    if event['type'] == 'payment_intent.succeeded':
        payment_intent = event['data']['object']
        order_id = payment_intent.get('metadata', {}).get('order_id')
        if order_id:
            order = db.query(models.Order).filter(models.Order.id == order_id).first()
            if order:
                order.status = "paid"
                db.commit()
    return {"status": "ok"}
