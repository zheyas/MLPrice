import asyncio
from datetime import datetime, timedelta
from typing import List
from sqlalchemy.orm import Session
from database import SessionLocal
import models
from ml.model import PricingModel
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PricingScheduler:
    """Планировщик для автоматического обновления цен на основе ML модели"""

    def __init__(self):
        self.model = PricingModel()
        self.model.load_model()

    async def analyze_and_update_prices(self):
        """Анализирует продажи и обновляет цены"""
        logger.info("Запуск анализа цен...")

        db = SessionLocal()

        try:
            if not self.model.is_trained:
                logger.info("Модель не обучена, начинаем обучение...")
                self.model.train(db)

            products = db.query(models.Product).filter(models.Product.stock > 0).all()

            if not products:
                logger.info("Нет товаров для анализа")
                return

            updated_count = 0
            for product in products:
                try:
                    sales_history = self.get_sales_history(db, product.id)
                    optimal_price, confidence = self.model.predict_optimal_price(
                        product, sales_history, db
                    )

                    if confidence > 0.5:
                        current_multiplier = self.get_current_multiplier(db, product.id)
                        new_multiplier = (optimal_price / product.base_price - 1) * 100

                        # Ограничиваем изменения
                        max_change = 20
                        new_multiplier = max(
                            current_multiplier - max_change,
                            min(current_multiplier + max_change, new_multiplier)
                        )

                        # Создаём новый модификатор
                        modifier = models.PriceModifier(
                            product_id=product.id,
                            modifier=round(new_multiplier),
                            reason=f"ML модель: автоматическая оптимизация (уверенность {confidence:.2f})"
                        )
                        db.add(modifier)

                        # Логируем в EventLog
                        log = models.EventLog(
                            product_id=product.id,
                            trigger_text="Автоматическое обновление ML модели",
                            parsed_product_name=product.name,
                            parsed_days=None,
                            new_price=optimal_price,
                            created_at=datetime.utcnow()
                        )
                        db.add(log)

                        updated_count += 1
                        logger.info(
                            f"Товар {product.id} ({product.name}): цена изменена на {new_multiplier:.1f}% (уверенность {confidence:.2f})")
                except Exception as e:
                    logger.error(f"Ошибка при обработке товара {product.id}: {e}")
                    continue

            db.commit()
            logger.info(f"Обновлено {updated_count} товаров")

        except Exception as e:
            logger.error(f"Ошибка при анализе цен: {e}")
            db.rollback()
        finally:
            db.close()

    def get_sales_history(self, db: Session, product_id: int, days: int = 30) -> List[float]:
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=days)

        order_items = db.query(models.OrderItem) \
            .join(models.Order) \
            .filter(
            models.OrderItem.product_id == product_id,
            models.Order.created_at >= start_date,
            models.Order.status == 'paid'
        ).all()

        daily_sales = {}
        for item in order_items:
            day = item.order.created_at.date()
            daily_sales[day] = daily_sales.get(day, 0) + item.quantity

        history = []
        for i in range(days):
            date = (end_date - timedelta(days=days - 1 - i)).date()
            history.append(float(daily_sales.get(date, 0)))

        return history

    def get_current_multiplier(self, db: Session, product_id: int) -> float:
        latest = db.query(models.PriceModifier) \
            .filter(models.PriceModifier.product_id == product_id) \
            .order_by(models.PriceModifier.created_at.desc()) \
            .first()
        return latest.modifier / 100 if latest else 0.0


async def run_pricing_scheduler():
    scheduler = PricingScheduler()
    while True:
        try:
            await scheduler.analyze_and_update_prices()
        except Exception as e:
            logger.error(f"Критическая ошибка в планировщике: {e}")
        await asyncio.sleep(6 * 60 * 60)  # 6 часов


def start_scheduler():
    import threading
    import asyncio

    def run_async_loop():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_pricing_scheduler())

    thread = threading.Thread(target=run_async_loop, daemon=True)
    thread.start()
    logger.info("Планировщик цен запущен")
