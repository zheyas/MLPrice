#!/usr/bin/env python3
import sys
import os
# Добавляем корневую директорию в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import engine, SessionLocal
import models
from datetime import datetime, timedelta
import random
import bcrypt

# Создаём таблицы
print("Создание таблиц в базе данных...")
models.Base.metadata.create_all(bind=engine)
print("Таблицы созданы успешно!")

# Категории товаров
CATEGORIES = [
    {"name": "Электроника", "slug": "electronics"},
    {"name": "Одежда", "slug": "clothing"},
    {"name": "Дом и сад", "slug": "home"},
    {"name": "Красота", "slug": "beauty"},
    {"name": "Спорт", "slug": "sport"},
    {"name": "Детям", "slug": "kids"},
    {"name": "Книги", "slug": "books"},
    {"name": "Зоотовары", "slug": "pets"},
    {"name": "Автотовары", "slug": "auto"},
    {"name": "Продукты", "slug": "food"},
]

# Товары для каждой категории (по 10 штук)
PRODUCTS_BY_CATEGORY = {
    "electronics": [
        {"name": "Смартфон Galaxy S23", "base_price": 79990, "image": "https://images.unsplash.com/photo-1610945415295-d9bbf067e59c"},
        {"name": "Ноутбук MacBook Air", "base_price": 99990, "image": "https://images.unsplash.com/photo-1611186871348-b1ce696e52c9"},
        # ... остальные товары (сокращено для читаемости)
    ],
    # ... остальные категории
}

def hash_password(password: str) -> str:
    if len(password) > 72:
        password = password[:72]
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def populate_database():
    db = SessionLocal()
    try:
        if db.query(models.Category).count() > 0:
            print("База данных уже содержит данные.")
            return

        # Создаём категории
        category_map = {}
        for cat_data in CATEGORIES:
            category = models.Category(
                name=cat_data["name"],
                slug=cat_data["slug"]
            )
            db.add(category)
            db.flush()
            category_map[cat_data["slug"]] = category.id
            print(f"Добавлена категория: {cat_data['name']}")

        # Создаём товары
        total_products = 0
        for cat_slug, products in PRODUCTS_BY_CATEGORY.items():
            category_id = category_map.get(cat_slug)
            if not category_id:
                continue

            for prod_data in products:
                slug = prod_data["name"].lower().replace(" ", "-").replace("'", "").replace('"', '')
                product = models.Product(
                    name=prod_data["name"],
                    slug=slug,
                    description=f"Описание для {prod_data['name']}",
                    base_price=prod_data["base_price"],
                    stock=random.randint(10, 100),
                    category_id=category_id,
                    image_url=prod_data["image"],
                    rating=round(random.uniform(3.5, 5.0), 1),
                    reviews=random.randint(10, 5000),
                    sales=random.randint(5, 500)
                )
                db.add(product)
                total_products += 1

        print(f"Добавлено товаров: {total_products}")

        # Создаём пользователей
        admin = models.User(
            email="admin@priceflow.com",
            hashed_password=hash_password("admin123"),
            full_name="Admin User",
            role="admin",
            is_active=True
        )
        db.add(admin)
        db.flush()

        user = models.User(
            email="user@example.com",
            hashed_password=hash_password("user123"),
            full_name="Test User",
            role="customer",
            is_active=True
        )
        db.add(user)
        db.flush()

        # Создаём корзины
        admin_cart = models.Cart(user_id=admin.id)
        user_cart = models.Cart(user_id=user.id)
        db.add(admin_cart)
        db.add(user_cart)

        db.commit()
        print("✅ База данных успешно заполнена!")
        print(f"👤 Админ: admin@priceflow.com / admin123")
        print(f"👤 Пользователь: user@example.com / user123")

    except Exception as e:
        print(f"❌ Ошибка: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    populate_database()