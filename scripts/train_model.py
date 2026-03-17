#!/usr/bin/env python3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import SessionLocal
from ml.model import PricingModel
from ml.scheduler import PricingScheduler
import models
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def quick_train():
    logger.info("=" * 50)
    logger.info("БЫСТРОЕ ОБУЧЕНИЕ МОДЕЛИ")
    logger.info("=" * 50)

    db = SessionLocal()
    try:
        products_count = db.query(models.Product).count()
        logger.info(f"Товаров в БД: {products_count}")

        if products_count == 0:
            logger.error("Нет товаров! Запустите: python scripts/populate_db.py")
            return

        model = PricingModel()
        model.train(db)

        if model.is_trained:
            logger.info(f"✓ Модель сохранена в {model.model_path}")
        else:
            logger.error("✗ Ошибка обучения")

    finally:
        db.close()


if __name__ == "__main__":
    quick_train()