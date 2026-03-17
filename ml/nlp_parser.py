import re
import logging

logger = logging.getLogger(__name__)


class NLPCommandParser:
    """NLP модель для понимания команд на русском языке"""

    def __init__(self):
        logger.info("NLP парсер инициализирован")

    def extract_product_name(self, text: str) -> str:
        """Извлекает название товара из текста"""
        # Ищем текст в кавычках
        quote_match = re.search(r'[\'"]([^\'"]+)[\'"]', text)
        if quote_match:
            return quote_match.group(1).strip()

        # Ищем после слова "товар"
        product_match = re.search(r'товар\s+([^,.]+)', text, re.IGNORECASE)
        if product_match:
            return product_match.group(1).strip()

        # Ищем название товара в начале предложения
        words = text.split()
        if len(words) > 2:
            known_products = ['MacBook', 'iPhone', 'Samsung', 'Xiaomi', 'Наушники', 'Кроссовки']
            for product in known_products:
                if product.lower() in text.lower():
                    for i, word in enumerate(words):
                        if product.lower() in word.lower():
                            name_parts = []
                            for j in range(i, min(i + 3, len(words))):
                                if words[j].lower() in ['за', 'на', 'в', 'по', 'уже', 'не', 'продажами', 'последние']:
                                    break
                                name_parts.append(words[j])
                            return ' '.join(name_parts)

        return None

    def extract_days(self, text: str) -> int:
        """Извлекает количество дней из текста"""
        days_match = re.search(r'(\d+)\s*(?:день|дней|дня|дн)', text)
        if days_match:
            return int(days_match.group(1))

        weeks_match = re.search(r'(\d+)\s*(?:недел|недели|недель)', text)
        if weeks_match:
            return int(weeks_match.group(1)) * 7

        return None

    def extract_sales_count(self, text: str) -> int:
        """Извлекает количество продаж из текста"""
        sales_match = re.search(r'(\d+)\s*(?:продаж|штук|экземпляр|товар)', text)
        if sales_match:
            return int(sales_match.group(1))

        numbers = re.findall(r'(\d+)', text)
        if numbers and len(numbers) >= 2:
            return int(numbers[0])

        return None

    def extract_percentage(self, text: str) -> int:
        """Извлекает процент из текста"""
        pct_match = re.search(r'(\d+)\s*%', text)
        if pct_match:
            return int(pct_match.group(1))
        return None

    def classify_intent(self, text: str) -> dict:
        """Классифицирует намерение пользователя"""
        text_lower = text.lower()

        sales_count = self.extract_sales_count(text)
        days = self.extract_days(text)

        action = 'unknown'
        confidence = 0.5

        # Команда на обновление цен по продажам
        if 'обновить цены' in text_lower and 'соответствии с продажами' in text_lower:
            action = 'update_by_sales'
            confidence = 0.95
            logger.info(f"Detected update_by_sales command with days: {days}")

        # Проверяем позитивные сценарии
        elif sales_count and sales_count > 0:
            if any(word in text_lower for word in ['купил', 'продал', 'продаж']):
                action = 'good_sales'
                confidence = 0.9
            elif days and sales_count / days > 0.5:
                action = 'good_sales'
                confidence = 0.85

        # Проверяем негативные сценарии
        elif any(word in text_lower for word in ['не покупа', 'нет продаж', 'не продаё', 'застой', 'плохо прода']):
            action = 'decrease'
            confidence = 0.9

        # Проверяем позитивные сценарии (хиты)
        elif any(word in text_lower for word in ['хит', 'популяр', 'разбирают', 'спрос раст', 'хорошо прода']):
            action = 'increase'
            confidence = 0.85

        # Сброс цен
        elif any(word in text_lower for word in ['сброс', 'базов', 'вернуть']):
            action = 'reset'
            confidence = 0.95

        # Сезонная распродажа
        elif any(word in text_lower for word in ['распродаж', 'сезонн']):
            action = 'seasonal'
            confidence = 0.9

        # Конкуренты
        elif any(word in text_lower for word in ['конкурент', 'снизил', 'рынок']):
            action = 'competitor'
            confidence = 0.8

        target = 'all'
        product_name = self.extract_product_name(text)
        if product_name:
            target = 'specific'

        percentage = self.extract_percentage(text)

        logger.info(
            f"Extracted - product: {product_name}, sales: {sales_count}, days: {days}, percentage: {percentage}")

        return {
            'action': action,
            'confidence': confidence,
            'target': target,
            'product_name': product_name,
            'sales_count': sales_count,
            'days': days,
            'percentage': percentage
        }

    def parse(self, text: str) -> list:
        """Основной метод парсинга"""
        intent = self.classify_intent(text)
        logger.info(f"Parsed intent: {intent}")

        if intent['confidence'] < 0.6:
            return [{
                'type': 'unknown',
                'reason': 'Не удалось понять команду'
            }]

        # НОВОЕ: Обновление цен по продажам за период
        if intent['action'] == 'update_by_sales':
            days = intent['days'] or 3  # по умолчанию 3 дня
            return [{
                'type': 'update_by_sales',
                'target': 'all',
                'days': days,
                'reason': f"Обновление цен по продажам за последние {days} дней"
            }]

        # Обработка хороших продаж
        if intent['action'] == 'good_sales':
            sales_count = intent['sales_count'] or 10
            days = intent['days'] or 14
            weekly_sales_rate = (sales_count / days) * 7
            percentage = min(int(weekly_sales_rate * 2), 30)
            reason = f"Хорошие продажи: {sales_count} за {days} дн. → повышение +{percentage}%"

            return [{
                'type': 'modify',
                'target': intent['target'],
                'product_name': intent['product_name'],
                'modifier': percentage,
                'reason': reason
            }]

        # Сброс цен
        if intent['action'] == 'reset':
            return [{
                'type': 'reset',
                'target': intent['target'],
                'product_name': intent['product_name'],
                'reason': 'Сброс к базовой цене'
            }]

        # Снижение цен
        elif intent['action'] == 'decrease':
            days = intent['days'] or 7
            percentage = min((days // 5) * 5, 30)
            days_text = f" за {days} дн." if days else ""
            return [{
                'type': 'modify',
                'target': intent['target'],
                'product_name': intent['product_name'],
                'modifier': -percentage,
                'reason': f"Нет продаж{days_text} → снижение {percentage}%"
            }]

        # Повышение цен
        elif intent['action'] == 'increase':
            percentage = intent['percentage'] or 15
            return [{
                'type': 'modify',
                'target': intent['target'],
                'product_name': intent['product_name'],
                'modifier': percentage,
                'reason': f"Высокий спрос → повышение +{percentage}%"
            }]

        # Сезонная распродажа
        elif intent['action'] == 'seasonal':
            percentage = intent['percentage'] or 15
            return [{
                'type': 'modify',
                'target': 'all',
                'product_name': None,
                'modifier': -percentage,
                'reason': f"Сезонная распродажа -{percentage}%"
            }]

        # Конкуренты
        elif intent['action'] == 'competitor':
            percentage = intent['percentage'] or 20
            return [{
                'type': 'modify',
                'target': intent['target'],
                'product_name': intent['product_name'],
                'modifier': -percentage,
                'reason': f"Конкуренты снизили цены → снижение {percentage}%"
            }]

        return [{
            'type': 'unknown',
            'reason': 'Не удалось определить действие'
        }]


# Глобальный экземпляр парсера
nlp_parser = NLPCommandParser()
