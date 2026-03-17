import re
from sqlalchemy.orm import Session
from typing import List, Tuple, Optional
from datetime import datetime, timedelta
import models
from ml.model import PricingModel

# Глобальный экземпляр модели
pricing_model = PricingModel()
pricing_model.load_model()


def get_product_current_price(product: models.Product, db: Session) -> float:
    """
    Получить текущую цену товара с учётом ML модели и ручных модификаторов.
    """
    latest_modifier = db.query(models.PriceModifier) \
        .filter(models.PriceModifier.product_id == product.id) \
        .order_by(models.PriceModifier.created_at.desc()) \
        .first()

    if latest_modifier and "ML модель" not in latest_modifier.reason:
        return product.base_price * (1 + latest_modifier.modifier / 100)

    if pricing_model.is_trained:
        from ml.scheduler import PricingScheduler
        scheduler = PricingScheduler()
        sales_history = scheduler.get_sales_history(db, product.id, days=30)

        optimal_price, confidence = pricing_model.predict_optimal_price(
            product, sales_history, db
        )

        if confidence > 0.7:
            return optimal_price

    if latest_modifier:
        return product.base_price * (1 + latest_modifier.modifier / 100)
    return product.base_price


def parse_admin_command(text: str) -> List[Tuple[Optional[str], int, str]]:
    """
    Парсит текстовую команду администратора и возвращает список кортежей
    (идентификатор товара/категории или None для всех, процент изменения, причина)
    """
    lower = text.lower()
    results = []

    # Сброс всех цен
    if any(word in lower for word in ['сброс', 'базов', 'сбросить все']):
        return [(None, 0, "Сброс к базовой цене")]

    # Сезонная распродажа для всех
    sale_match = re.search(r'распродаж[аи].*?(\d+)%|сниз.*?все.*?(\d+)%|(\d+)%.*?все', lower)
    if sale_match:
        pct = next((int(x) for x in sale_match.groups() if x), 15)
        return [(None, -pct, f"Сезонная скидка {pct}%")]

    # Поиск по категориям
    categories = {
        'электроник': 'electronics',
        'одежд': 'clothing',
        'дом': 'home',
        'красот': 'beauty',
        'спорт': 'sport',
        'книг': 'books',
        'детск': 'kids',
        'зоо': 'pets',
        'авто': 'auto',
        'продукт': 'food'
    }

    for cat_ru, cat_en in categories.items():
        if cat_ru in lower:
            return [('category', cat_en, 0, "")]

    # Извлечение процента
    pct_match = re.search(r'(\d+)\s*%', lower)

    # Извлечение количества дней (поддерживаем "2 недели", "14 дней", "10 дней")
    days_match = re.search(r'(\d+)\s*(?:недел[ию]|дн[ейя]|день)', lower)
    days = 7  # значение по умолчанию
    if days_match:
        days = int(days_match.group(1))
        # Если это недели, умножаем на 7
        if 'недел' in lower:
            days = days * 7

    # Поиск конкретного товара по названию (ищем в кавычках)
    product_match = re.search(r'[\'"]([^\'"]+)[\'"]', text)

    if not product_match:
        # Ищем после слова "товар"
        product_match = re.search(r'товар\s+([^,.]+)', text, re.IGNORECASE)

    if not product_match:
        # Ищем названия конкретных товаров из базы
        common_products = [
            'макбук', 'macbook', 'ноутбук', 'air',
            'самсунг', 'samsung', 'галакси', 'galaxy',
            'айфон', 'iphone', 'кроссовк', 'наушник'
        ]
        for prod in common_products:
            if prod in lower:
                product_name = prod
                break
        else:
            product_name = None
    else:
        product_name = product_match.group(1).strip()

    # Определяем направление изменения
    if any(word in lower for word in ['не покупа', 'нет продаж', 'не продаё', 'застой', 'не купил']):
        modifier = -min(days * 2 + 5, 40)  # 2% за день + база 5%
        reason = f"Нет продаж {days} дн. → снижение {abs(int(modifier))}%"
    elif any(word in lower for word in ['спрос раст', 'хит', 'популяр', 'разбирают', 'горяч']):
        modifier = int(pct_match.group(1)) if pct_match else 15
        reason = f"Высокий спрос → повышение +{modifier}%"
    elif any(word in lower for word in ['конкурент', 'снизил', 'дешевле у других']):
        modifier = -int(pct_match.group(1)) if pct_match else -20
        reason = f"Конкуренция → снижение {abs(modifier)}%"
    elif any(word in lower for word in ['сниз', 'скидк', 'дешевл', 'уценк']):
        modifier = -int(pct_match.group(1)) if pct_match else -15
        reason = f"Снижение цены {abs(modifier)}%"
    elif any(word in lower for word in ['подня', 'дорож', 'увелич']):
        modifier = int(pct_match.group(1)) if pct_match else 10
        reason = f"Повышение цены +{modifier}%"
    else:
        modifier = -10
        reason = "Автокоррекция -10%"

    return [(product_name, modifier, reason)]
