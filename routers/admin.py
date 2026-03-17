from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, UploadFile, File
from sqlalchemy.orm import Session
from typing import List, Optional
from database import get_db
import models
import schemas
from auth import get_current_admin, get_password_hash
from utils import get_product_current_price
from ml.model import PricingModel
from ml.scheduler import PricingScheduler
from ml.nlp_parser import nlp_parser
from datetime import datetime, timedelta
import logging
import os
import shutil
import uuid

router = APIRouter(prefix="/admin", tags=["admin"])
logger = logging.getLogger(__name__)


# ==================== FILE UPLOAD ====================

@router.post("/upload")
async def upload_file(
        file: UploadFile = File(...),
        admin: models.User = Depends(get_current_admin)
):
    """Загрузка файла изображения"""

    allowed_types = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Неподдерживаемый тип файла")

    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Файл слишком большой (максимум 5MB)")

    upload_dir = "static/uploads"
    os.makedirs(upload_dir, exist_ok=True)

    file_extension = os.path.splitext(file.filename)[1]
    filename = f"{uuid.uuid4().hex}{file_extension}"
    file_path = os.path.join(upload_dir, filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    file_url = f"/static/uploads/{filename}"

    return {"url": file_url, "filename": filename}


# ==================== PRODUCTS CRUD ====================

@router.get("/products", response_model=List[schemas.ProductOut])
def get_all_products(
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=1000),
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить все товары"""
    products = db.query(models.Product).offset(skip).limit(limit).all()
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


@router.get("/products/{product_id}", response_model=schemas.ProductOut)
def get_product(
        product_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить товар по ID"""
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    p_dict = {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "description": product.description,
        "base_price": product.base_price,
        "stock": product.stock,
        "category_id": product.category_id,
        "image_url": product.image_url,
        "rating": product.rating,
        "reviews": product.reviews,
        "sales": product.sales,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "current_price": get_product_current_price(product, db)
    }
    return schemas.ProductOut(**p_dict)


@router.post("/products", response_model=schemas.ProductOut)
def create_product(
        product: schemas.ProductCreate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Создать новый товар"""
    existing = db.query(models.Product).filter(models.Product.slug == product.slug).first()
    if existing:
        raise HTTPException(status_code=400, detail="Product with this slug already exists")

    new_product = models.Product(**product.dict())
    db.add(new_product)
    db.commit()
    db.refresh(new_product)

    p_dict = {
        "id": new_product.id,
        "name": new_product.name,
        "slug": new_product.slug,
        "description": new_product.description,
        "base_price": new_product.base_price,
        "stock": new_product.stock,
        "category_id": new_product.category_id,
        "image_url": new_product.image_url,
        "rating": new_product.rating,
        "reviews": new_product.reviews,
        "sales": new_product.sales,
        "created_at": new_product.created_at,
        "updated_at": new_product.updated_at,
        "current_price": get_product_current_price(new_product, db)
    }
    return schemas.ProductOut(**p_dict)


@router.put("/products/{product_id}", response_model=schemas.ProductOut)
def update_product(
        product_id: int,
        product_update: schemas.ProductUpdate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Обновить товар"""
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    for key, value in product_update.dict(exclude_unset=True).items():
        setattr(product, key, value)

    db.commit()
    db.refresh(product)

    p_dict = {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "description": product.description,
        "base_price": product.base_price,
        "stock": product.stock,
        "category_id": product.category_id,
        "image_url": product.image_url,
        "rating": product.rating,
        "reviews": product.reviews,
        "sales": product.sales,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "current_price": get_product_current_price(product, db)
    }
    return schemas.ProductOut(**p_dict)


@router.delete("/products/{product_id}")
def delete_product(
        product_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Удалить товар"""
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    db.delete(product)
    db.commit()
    return {"message": "Product deleted successfully"}


# ==================== CATEGORIES CRUD ====================

@router.get("/categories", response_model=List[schemas.CategoryOut])
def get_all_categories(
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить все категории"""
    return db.query(models.Category).all()


@router.get("/categories/{category_id}", response_model=schemas.CategoryOut)
def get_category(
        category_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить категорию по ID"""
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    return category


@router.post("/categories", response_model=schemas.CategoryOut)
def create_category(
        category: schemas.CategoryCreate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Создать новую категорию"""
    existing = db.query(models.Category).filter(models.Category.slug == category.slug).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category with this slug already exists")

    new_category = models.Category(**category.dict())
    db.add(new_category)
    db.commit()
    db.refresh(new_category)
    return new_category


@router.put("/categories/{category_id}", response_model=schemas.CategoryOut)
def update_category(
        category_id: int,
        category_update: schemas.CategoryUpdate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Обновить категорию"""
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    for key, value in category_update.dict(exclude_unset=True).items():
        setattr(category, key, value)

    db.commit()
    db.refresh(category)
    return category


@router.delete("/categories/{category_id}")
def delete_category(
        category_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Удалить категорию"""
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    products = db.query(models.Product).filter(models.Product.category_id == category_id).count()
    if products > 0:
        raise HTTPException(status_code=400, detail="Cannot delete category with products")

    db.delete(category)
    db.commit()
    return {"message": "Category deleted successfully"}


# ==================== USERS CRUD ====================

@router.get("/users", response_model=List[schemas.UserOut])
def get_all_users(
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=1000),
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить всех пользователей"""
    return db.query(models.User).offset(skip).limit(limit).all()


@router.get("/users/{user_id}", response_model=schemas.UserOut)
def get_user(
        user_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить пользователя по ID"""
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.post("/users", response_model=schemas.UserOut)
def create_user(
        user: schemas.UserCreate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Создать нового пользователя"""
    existing = db.query(models.User).filter(models.User.email == user.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = get_password_hash(user.password)
    new_user = models.User(
        email=user.email,
        hashed_password=hashed_password,
        full_name=user.full_name,
        role=user.role,
        avatar_url=user.avatar_url
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    cart = models.Cart(user_id=new_user.id)
    db.add(cart)
    db.commit()

    return new_user


@router.put("/users/{user_id}", response_model=schemas.UserOut)
def update_user(
        user_id: int,
        user_update: schemas.UserUpdate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Обновить пользователя"""
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user_update.email and user_update.email != user.email:
        existing = db.query(models.User).filter(models.User.email == user_update.email).first()
        if existing:
            raise HTTPException(status_code=400, detail="Email already registered")

    update_data = user_update.dict(exclude_unset=True)
    if 'password' in update_data:
        update_data['hashed_password'] = get_password_hash(update_data.pop('password'))

    for key, value in update_data.items():
        setattr(user, key, value)

    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}")
def delete_user(
        user_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Удалить пользователя"""
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")

    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    db.delete(user)
    db.commit()
    return {"message": "User deleted successfully"}


# ==================== PRICE MODIFIERS ====================

@router.get("/modifiers", response_model=List[schemas.PriceModifierOut])
def get_all_modifiers(
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=1000),
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить все модификаторы цен"""
    return db.query(models.PriceModifier).order_by(models.PriceModifier.created_at.desc()).offset(skip).limit(
        limit).all()


@router.get("/modifiers/product/{product_id}", response_model=List[schemas.PriceModifierOut])
def get_product_modifiers(
        product_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить модификаторы для конкретного товара"""
    return db.query(models.PriceModifier) \
        .filter(models.PriceModifier.product_id == product_id) \
        .order_by(models.PriceModifier.created_at.desc()) \
        .all()


@router.post("/modifiers", response_model=schemas.PriceModifierOut)
def create_modifier(
        modifier: schemas.PriceModifierCreate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Создать новый модификатор цены"""
    product = db.query(models.Product).filter(models.Product.id == modifier.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    db_modifier = models.PriceModifier(**modifier.dict())
    db.add(db_modifier)
    db.commit()
    db.refresh(db_modifier)
    return db_modifier


@router.put("/modifiers/{modifier_id}", response_model=schemas.PriceModifierOut)
def update_modifier(
        modifier_id: int,
        modifier_update: schemas.PriceModifierUpdate,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Обновить модификатор"""
    db_modifier = db.query(models.PriceModifier).filter(models.PriceModifier.id == modifier_id).first()
    if not db_modifier:
        raise HTTPException(status_code=404, detail="Modifier not found")

    for key, value in modifier_update.dict(exclude_unset=True).items():
        setattr(db_modifier, key, value)

    db.commit()
    db.refresh(db_modifier)
    return db_modifier


@router.delete("/modifiers/{modifier_id}")
def delete_modifier(
        modifier_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Удалить модификатор"""
    db_modifier = db.query(models.PriceModifier).filter(models.PriceModifier.id == modifier_id).first()
    if not db_modifier:
        raise HTTPException(status_code=404, detail="Modifier not found")

    db.delete(db_modifier)
    db.commit()
    return {"message": "Modifier deleted successfully"}


# ==================== CONFIGURATION ====================

@router.get("/config")
def get_config():
    """Получить конфигурацию"""
    return {
        "site_title": "PriceFlow",
        "promo_banner": "🔥 Динамические цены обновляются в реальном времени — следите за скидками!",
        "background_color": "#0a0f14",
        "accent_color": "#FF69B4",
        "text_color": "#e5e7eb",
        "surface_color": "#1a1f25",
        "action_color": "#FF69B4",
        "font_family": "Manrope",
        "font_size": 14
    }


@router.post("/config")
def update_config(config: dict):
    """Обновить конфигурацию"""
    return {"status": "ok", "config": config}


# ==================== SEARCH FUNCTION ====================

def search_products(db: Session, search_term: str) -> list:
    """Улучшенный поиск товаров по названию"""
    if not search_term:
        return []

    clean_term = search_term.lower()
    stop_words = ['покупали', 'купили', 'продали', 'штук', 'экземпляров', 'товар', 'за', 'не', 'уже']
    for word in stop_words:
        clean_term = clean_term.replace(f' {word}', '')
        clean_term = clean_term.replace(f'{word} ', '')

    clean_term = clean_term.strip()

    products = db.query(models.Product).filter(
        models.Product.name.ilike(f"%{clean_term}%")
    ).all()

    if products:
        return products

    words = clean_term.split()
    for word in words:
        if len(word) > 3:
            products = db.query(models.Product).filter(
                models.Product.name.ilike(f"%{word}%")
            ).all()
            if products:
                return products

    keywords = {
        'macbook': 'MacBook',
        'air': 'Air',
        'samsung': 'Samsung',
        'galaxy': 'Galaxy',
        'iphone': 'iPhone',
        'xiaomi': 'Xiaomi',
        'наушники': 'Наушники',
        'кроссовки': 'Кроссовки',
    }

    for key, value in keywords.items():
        if key in clean_term:
            products = db.query(models.Product).filter(
                models.Product.name.ilike(f"%{value}%")
            ).all()
            if products:
                return products

    return []


# ==================== COMMAND PROCESSING WITH NLP ====================

@router.post("/command", response_model=List[schemas.CommandResult])
async def apply_command(
        command: schemas.AdminCommand,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Применить текстовую команду для изменения цен с использованием NLP"""

    # Парсим команду через NLP
    parsed_commands = nlp_parser.parse(command.text)
    logger.info(f"Parsed command: {parsed_commands}")

    results = []

    for cmd in parsed_commands:
        if cmd['type'] == 'unknown':
            raise HTTPException(status_code=400, detail=cmd['reason'])

        # НОВОЕ: Обновление цен по продажам за период
        if cmd['type'] == 'update_by_sales':
            from ml.scheduler import PricingScheduler
            scheduler = PricingScheduler()

            # Получаем все товары
            products = db.query(models.Product).all()
            days = cmd['days']

            for product in products:
                # Получаем историю продаж за указанный период
                sales_history = scheduler.get_sales_history(db, product.id, days=days)
                total_sales = sum(sales_history)

                old_price = get_product_current_price(product, db)

                # Рассчитываем изменение цены на основе продаж
                if total_sales == 0:
                    # Нет продаж - снижаем цену
                    modifier = -10
                    reason = f"Нет продаж за {days} дней → снижение 10%"
                elif total_sales > 10:
                    # Много продаж - повышаем цену
                    modifier = min(5 + (total_sales // 5) * 2, 20)
                    reason = f"Хорошие продажи ({total_sales} за {days} дн.) → повышение +{modifier}%"
                else:
                    # Мало продаж - небольшое снижение
                    modifier = -5
                    reason = f"Низкие продажи ({total_sales} за {days} дн.) → снижение 5%"

                # Создаём модификатор
                modifier_obj = models.PriceModifier(
                    product_id=product.id,
                    modifier=modifier,
                    reason=f"Авто: {reason}"
                )
                db.add(modifier_obj)

                new_price = product.base_price * (1 + modifier / 100)

                # Логируем
                log = models.EventLog(
                    product_id=product.id,
                    trigger_text=command.text,
                    parsed_product_name=product.name,
                    parsed_days=days,
                    new_price=new_price,
                    created_at=datetime.utcnow()
                )
                db.add(log)

                results.append(schemas.CommandResult(
                    product_id=product.id,
                    product_name=product.name,
                    old_price=old_price,
                    new_price=new_price,
                    reason=reason
                ))

            db.commit()
            return results

        # Сброс цен
        elif cmd['type'] == 'reset':
            products = []
            if cmd['target'] == 'specific' and cmd.get('product_name'):
                products = search_products(db, cmd['product_name'])
            else:
                products = db.query(models.Product).all()

            for product in products:
                old_price = get_product_current_price(product, db)

                # Создаём модификатор для сброса
                modifier = models.PriceModifier(
                    product_id=product.id,
                    modifier=0,
                    reason=cmd['reason']
                )
                db.add(modifier)

                new_price = product.base_price

                # Логируем
                log = models.EventLog(
                    product_id=product.id,
                    trigger_text=command.text,
                    parsed_product_name=product.name,
                    parsed_days=None,
                    new_price=new_price,
                    created_at=datetime.utcnow()
                )
                db.add(log)

                logger.info(f"Reset price for {product.name}: {old_price:.2f} -> {new_price:.2f}")

                results.append(schemas.CommandResult(
                    product_id=product.id,
                    product_name=product.name,
                    old_price=old_price,
                    new_price=new_price,
                    reason=cmd['reason']
                ))

        # Изменение цен (модификация)
        elif cmd['type'] == 'modify':
            products = []
            if cmd['target'] == 'specific' and cmd.get('product_name'):
                products = search_products(db, cmd['product_name'])
            else:
                products = db.query(models.Product).all()

            for product in products:
                old_price = get_product_current_price(product, db)

                # Создаём новый модификатор
                modifier = models.PriceModifier(
                    product_id=product.id,
                    modifier=cmd['modifier'],
                    reason=f"Админ: {cmd['reason']}"
                )
                db.add(modifier)

                new_price = product.base_price * (1 + cmd['modifier'] / 100)

                # Логируем
                log = models.EventLog(
                    product_id=product.id,
                    trigger_text=command.text,
                    parsed_product_name=product.name,
                    parsed_days=cmd.get('days'),
                    new_price=new_price,
                    created_at=datetime.utcnow()
                )
                db.add(log)

                logger.info(
                    f"Modified price for {product.name}: {old_price:.2f} -> {new_price:.2f} ({cmd['modifier']}%)")

                results.append(schemas.CommandResult(
                    product_id=product.id,
                    product_name=product.name,
                    old_price=old_price,
                    new_price=new_price,
                    reason=cmd['reason']
                ))

    db.commit()
    return results

# ==================== HOURLY UPDATE ====================

@router.post("/ml/apply-hourly")
async def apply_hourly_update(
        background_tasks: BackgroundTasks,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Применить ML предсказания если прошло больше часа"""

    last_modifier = db.query(models.PriceModifier) \
        .filter(models.PriceModifier.reason.contains("ML модель")) \
        .order_by(models.PriceModifier.created_at.desc()) \
        .first()

    now = datetime.utcnow()

    if not last_modifier or (now - last_modifier.created_at) > timedelta(hours=1):
        scheduler = PricingScheduler()
        background_tasks.add_task(scheduler.analyze_and_update_prices)

        log_entry = models.EventLog(
            trigger_text="Автоматическое обновление (каждый час)",
            parsed_product_name="all",
            parsed_days=None,
            new_price=None,
            created_at=now
        )
        db.add(log_entry)
        db.commit()

        return {
            "message": "Запущено обновление цен по расписанию",
            "last_update": last_modifier.created_at.isoformat() if last_modifier else None
        }
    else:
        minutes_ago = int((now - last_modifier.created_at).total_seconds() / 60)
        return {
            "message": f"Последнее обновление было {minutes_ago} минут назад. Следующее обновление через {60 - minutes_ago} минут.",
            "last_update": last_modifier.created_at.isoformat()
        }


# ==================== ML ENDPOINTS ====================

@router.post("/ml/train")
async def train_model(
        background_tasks: BackgroundTasks,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Запуск обучения модели"""

    def train_task():
        model = PricingModel()
        model.train(db)

    background_tasks.add_task(train_task)
    return {"message": "Обучение модели запущено"}


@router.post("/ml/predict/{product_id}")
async def predict_price(
        product_id: int,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить предсказание оптимальной цены"""
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    model = PricingModel()
    if not model.load_model():
        raise HTTPException(status_code=400, detail="Модель не обучена")

    scheduler = PricingScheduler()
    sales_history = scheduler.get_sales_history(db, product_id)

    optimal_price, confidence = model.predict_optimal_price(product, sales_history, db)

    return {
        "product_id": product_id,
        "product_name": product.name,
        "base_price": product.base_price,
        "optimal_price": optimal_price,
        "confidence": confidence,
        "recommended_change_percent": round((optimal_price / product.base_price - 1) * 100, 1)
    }


@router.post("/ml/apply-all")
async def apply_ml_predictions(
        background_tasks: BackgroundTasks,
        admin: models.User = Depends(get_current_admin)
):
    """Применить ML предсказания ко всем товарам"""
    scheduler = PricingScheduler()
    background_tasks.add_task(scheduler.analyze_and_update_prices)
    return {"message": "Запущено применение ML предсказаний"}


# ==================== HISTORY ====================

@router.get("/history", response_model=List[dict])
def get_price_history(
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=1000),
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить историю изменений цен"""
    modifiers = db.query(models.PriceModifier) \
        .order_by(models.PriceModifier.created_at.desc()) \
        .offset(skip).limit(limit) \
        .all()

    result = []
    for mod in modifiers:
        product = db.query(models.Product).filter(models.Product.id == mod.product_id).first()
        result.append({
            "id": mod.id,
            "product_id": mod.product_id,
            "product_name": product.name if product else "Unknown",
            "modifier": mod.modifier,
            "reason": mod.reason,
            "created_at": mod.created_at.isoformat()
        })

    return result


@router.get("/orders", response_model=List[dict])
def get_all_orders(
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=1000),
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Получить все заказы для админки"""
    orders = db.query(models.Order).order_by(models.Order.created_at.desc()).offset(skip).limit(limit).all()

    result = []
    for order in orders:
        user = db.query(models.User).filter(models.User.id == order.user_id).first()
        items_count = db.query(models.OrderItem).filter(models.OrderItem.order_id == order.id).count()

        result.append({
            "id": order.id,
            "user_id": order.user_id,
            "user_email": user.email if user else "Unknown",
            "total_amount": order.total_amount,
            "status": order.status,
            "items_count": items_count,
            "created_at": order.created_at.isoformat(),
            "payment_method": order.payment_method
        })

    return result


@router.put("/orders/{order_id}/status")
def update_order_status(
        order_id: int,
        status: str,
        db: Session = Depends(get_db),
        admin: models.User = Depends(get_current_admin)
):
    """Обновить статус заказа"""
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    valid_statuses = ["pending", "paid", "shipped", "delivered", "cancelled"]
    if status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of: {valid_statuses}")

    order.status = status
    db.commit()

    return {"message": f"Order status updated to {status}"}
