from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime

# User schemas
class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None

class UserCreate(UserBase):
    password: str
    role: Optional[str] = "customer"

class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None
    avatar_url: Optional[str] = None
    password: Optional[str] = None

class UserOut(UserBase):
    id: int
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None

# Category schemas
class CategoryBase(BaseModel):
    name: str
    slug: str
    parent_id: Optional[int] = None
    image_url: Optional[str] = None

class CategoryCreate(CategoryBase):
    pass

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    parent_id: Optional[int] = None
    image_url: Optional[str] = None

class CategoryOut(CategoryBase):
    id: int

    class Config:
        from_attributes = True

# Product schemas
class ProductBase(BaseModel):
    name: str
    slug: str
    description: Optional[str] = None
    base_price: float
    stock: int = 0
    category_id: Optional[int] = None
    image_url: Optional[str] = None
    rating: float = 0.0
    reviews: int = 0
    sales: int = 0

class ProductCreate(ProductBase):
    pass

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    base_price: Optional[float] = None
    stock: Optional[int] = None
    category_id: Optional[int] = None
    image_url: Optional[str] = None
    rating: Optional[float] = None
    reviews: Optional[int] = None
    sales: Optional[int] = None

class ProductOut(ProductBase):
    id: int
    created_at: datetime
    updated_at: datetime
    current_price: Optional[float] = None

    class Config:
        from_attributes = True

# PriceModifier schemas
class PriceModifierBase(BaseModel):
    product_id: int
    modifier: int
    reason: Optional[str] = None

class PriceModifierCreate(PriceModifierBase):
    pass

class PriceModifierUpdate(BaseModel):
    modifier: Optional[int] = None
    reason: Optional[str] = None

class PriceModifierOut(PriceModifierBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

# Cart schemas
class CartItemBase(BaseModel):
    product_id: int
    quantity: int = 1

class CartItemCreate(CartItemBase):
    pass

class CartItemOut(BaseModel):
    id: int
    product: ProductOut
    quantity: int
    total_price: float

    class Config:
        from_attributes = True

class CartOut(BaseModel):
    id: int
    items: List[CartItemOut] = []
    total_amount: float = 0
    items_count: int = 0

    class Config:
        from_attributes = True


class OrderItemCreate(BaseModel):
    product_id: int
    quantity: int


# Добавляем схему для элемента заказа в ответе
class OrderItemOut(BaseModel):
    id: int
    product_id: int
    quantity: int
    price_at_time: float
    product_name: Optional[str] = None  # Добавляем для удобства

    class Config:
        from_attributes = True


class OrderCreate(BaseModel):
    shipping_address: str
    payment_method: str = "stripe"


class OrderOut(BaseModel):
    id: int
    user_id: int
    total_amount: float
    status: str
    shipping_address: str
    payment_method: Optional[str]
    stripe_payment_intent_id: Optional[str]
    created_at: datetime
    items: List[OrderItemOut] = []  # Теперь используем правильную схему

    class Config:
        from_attributes = True

# Admin command schemas
class AdminCommand(BaseModel):
    text: str = Field(..., example="Наушники не покупают уже 10 дней")

class CommandResult(BaseModel):
    product_id: int
    product_name: str
    old_price: float
    new_price: float
    reason: str
