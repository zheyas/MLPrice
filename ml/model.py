import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import List, Tuple
import pandas as pd
import models
import joblib
import os


# Конфигурация модели
class PricingConfig:
    sequence_length = 30  # количество дней для анализа
    hidden_size = 128
    num_layers = 3
    dropout = 0.2
    learning_rate = 0.001
    batch_size = 32
    num_epochs = 100
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

    # Параметры для ценообразования
    min_price_factor = 0.7  # минимальная цена = базовая * 0.7
    max_price_factor = 1.5  # максимальная цена = базовая * 1.5
    profit_weight = 0.6  # вес прибыли в функции потерь
    sales_weight = 0.4  # вес объёма продаж


class PricingDataset(Dataset):
    """Датасет для обучения модели ценообразования"""

    def __init__(self, sales_data: pd.DataFrame, sequence_length: int):
        """
        sales_data: DataFrame с колонками:
            - product_id
            - date
            - sales_count
            - price
            - day_of_week
            - month
            - is_weekend
            - is_holiday
        """
        self.sequence_length = sequence_length
        self.sequences = []
        self.targets = []
        self.product_ids = []

        # Проверяем, есть ли данные
        if len(sales_data) == 0:
            return

        # Группируем по товарам
        for product_id in sales_data['product_id'].unique():
            product_data = sales_data[sales_data['product_id'] == product_id].sort_values('date')

            # Создаём последовательности
            for i in range(len(product_data) - sequence_length):
                seq = product_data.iloc[i:i + sequence_length][
                    ['sales_count', 'price', 'day_of_week', 'month', 'is_weekend', 'is_holiday']
                ].values
                target = product_data.iloc[i + sequence_length]['sales_count']

                self.sequences.append(seq)
                self.targets.append(target)
                self.product_ids.append(product_id)

    def __len__(self):
        return len(self.sequences)

    def __getitem__(self, idx):
        return (
            torch.FloatTensor(self.sequences[idx]),
            torch.FloatTensor([self.targets[idx]])
        )


class AttentionLayer(nn.Module):
    """Механизм внимания для выделения важных моментов в последовательности"""

    def __init__(self, hidden_size):
        super().__init__()
        self.attention = nn.Linear(hidden_size, 1)

    def forward(self, lstm_outputs):
        # lstm_outputs: (batch_size, seq_len, hidden_size)
        attention_weights = torch.softmax(self.attention(lstm_outputs), dim=1)
        # attention_weights: (batch_size, seq_len, 1)
        context = torch.sum(attention_weights * lstm_outputs, dim=1)
        return context, attention_weights


class PricingLSTM(nn.Module):
    """LSTM модель с механизмом внимания для прогнозирования продаж и оптимизации цен"""

    def __init__(self, input_size, hidden_size, num_layers, dropout):
        super().__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers

        # LSTM слой
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0
        )

        # Механизм внимания
        self.attention = AttentionLayer(hidden_size)

        # Слои для прогноза продаж и оптимальной цены
        self.fc_sales = nn.Sequential(
            nn.Linear(hidden_size, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 1)
        )

        self.fc_price = nn.Sequential(
            nn.Linear(hidden_size, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 1),
            nn.Sigmoid()  # для нормализации [0, 1]
        )

    def forward(self, x):
        # x: (batch_size, seq_len, input_size)
        lstm_out, _ = self.lstm(x)
        # lstm_out: (batch_size, seq_len, hidden_size)

        context, attention_weights = self.attention(lstm_out)
        # context: (batch_size, hidden_size)

        # Прогноз продаж
        predicted_sales = self.fc_sales(context)

        # Прогноз оптимального множителя цены
        price_multiplier = self.fc_price(context)  # в диапазоне [0, 1]

        return predicted_sales, price_multiplier, attention_weights


class PricingModel:
    """Основной класс для работы с моделью ценообразования"""

    def __init__(self, config: PricingConfig = None):
        self.config = config or PricingConfig()
        self.model = None
        self.scaler = None
        self.is_trained = False
        self.model_path = "app/ml/saved_models/pricing_model.pth"
        self.scaler_path = "app/ml/saved_models/scaler.pkl"

        # Создаём директорию для сохранения моделей
        os.makedirs("app/ml/saved_models", exist_ok=True)

    def prepare_features(self, db: Session, days_back: int = 365) -> pd.DataFrame:
        """Подготовка данных для обучения из базы данных"""

        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=days_back)

        # Получаем все оплаченные заказы за период
        orders = db.query(models.Order).filter(
            models.Order.created_at >= start_date,
            models.Order.status == 'paid'
        ).all()

        if not orders:
            print("Нет данных о заказах, генерируем синтетические данные")
            return self.generate_synthetic_data()

        order_ids = [o.id for o in orders]

        # Получаем элементы заказов
        order_items = db.query(models.OrderItem).filter(
            models.OrderItem.order_id.in_(order_ids)
        ).all()

        # Создаём DataFrame
        data = []
        for item in order_items:
            order = next(o for o in orders if o.id == item.order_id)
            data.append({
                'product_id': item.product_id,
                'date': order.created_at.date(),
                'sales_count': item.quantity,
                'price': item.price_at_time,
                'day_of_week': order.created_at.weekday(),
                'month': order.created_at.month,
                'is_weekend': 1 if order.created_at.weekday() >= 5 else 0,
                'is_holiday': 0  # здесь можно добавить определение праздников
            })

        if not data:
            print("Нет данных для обучения, генерируем синтетические данные")
            return self.generate_synthetic_data()

        df = pd.DataFrame(data)

        # Агрегируем по дням
        df = df.groupby(['product_id', 'date']).agg({
            'sales_count': 'sum',
            'price': 'mean',
            'day_of_week': 'first',
            'month': 'first',
            'is_weekend': 'first',
            'is_holiday': 'first'
        }).reset_index()

        return df

    def train(self, db: Session):
        """Обучение модели на исторических данных"""

        print("Подготовка данных для обучения...")
        df = self.prepare_features(db)

        if len(df) < 100:
            print("Недостаточно данных для обучения. Используем тестовые данные.")
            df = self.generate_synthetic_data()

        # Нормализация данных
        from sklearn.preprocessing import StandardScaler
        self.scaler = StandardScaler()

        feature_columns = ['sales_count', 'price', 'day_of_week', 'month', 'is_weekend', 'is_holiday']

        # Проверяем, что данные не пустые
        if len(df) == 0:
            print("Нет данных для обучения")
            return

        # Нормализуем только числовые колонки
        df_scaled = df.copy()
        df_scaled[feature_columns] = self.scaler.fit_transform(df[feature_columns])

        # Создаём датасет
        dataset = PricingDataset(df_scaled, self.config.sequence_length)

        if len(dataset) == 0:
            print("Недостаточно данных для создания последовательностей")
            return

        dataloader = DataLoader(dataset, batch_size=self.config.batch_size, shuffle=True)

        # Инициализация модели
        input_size = len(feature_columns)
        self.model = PricingLSTM(
            input_size=input_size,
            hidden_size=self.config.hidden_size,
            num_layers=self.config.num_layers,
            dropout=self.config.dropout
        ).to(self.config.device)

        # Оптимизатор и функция потерь
        optimizer = optim.Adam(self.model.parameters(), lr=self.config.learning_rate)
        criterion_sales = nn.MSELoss()
        criterion_price = nn.L1Loss()  # для ценового множителя

        print(f"Обучение на устройстве: {self.config.device}")
        print(f"Количество семплов: {len(dataset)}")

        # Обучение
        self.model.train()
        for epoch in range(self.config.num_epochs):
            total_loss = 0
            for batch_idx, (sequences, targets) in enumerate(dataloader):
                sequences = sequences.to(self.config.device)
                targets = targets.to(self.config.device)

                optimizer.zero_grad()

                predicted_sales, price_multiplier, _ = self.model(sequences)

                # Комбинированная функция потерь
                loss_sales = criterion_sales(predicted_sales, targets)

                # Для цены используем регуляризацию, чтобы не было экстремальных значений
                loss_price = criterion_price(
                    price_multiplier,
                    torch.ones_like(price_multiplier) * 0.5  # стремимся к среднему
                )

                loss = self.config.sales_weight * loss_sales + \
                       (1 - self.config.sales_weight) * loss_price

                loss.backward()
                optimizer.step()

                total_loss += loss.item()

            if (epoch + 1) % 10 == 0:
                avg_loss = total_loss / len(dataloader)
                print(f"Epoch [{epoch + 1}/{self.config.num_epochs}], Loss: {avg_loss:.4f}")

        self.is_trained = True
        self.save_model()
        print("Обучение завершено!")

    def generate_synthetic_data(self) -> pd.DataFrame:
        """Генерация синтетических данных для тестирования"""

        np.random.seed(42)
        data = []

        # Генерируем данные для 20 товаров за 200 дней
        for product_id in range(1, 21):
            base_sales = np.random.randint(5, 50)
            base_price = np.random.randint(1000, 10000)

            for day in range(200):
                date = datetime.now() - timedelta(days=199 - day)

                # Сезонность
                season_factor = 1 + 0.3 * np.sin(2 * np.pi * day / 30)

                # День недели (больше продаж в выходные)
                weekend_factor = 1.5 if date.weekday() >= 5 else 1.0

                # Случайные колебания
                random_factor = np.random.normal(1, 0.2)

                sales = int(base_sales * season_factor * weekend_factor * random_factor)

                data.append({
                    'product_id': product_id,
                    'date': date.date(),
                    'sales_count': max(0, sales),
                    'price': base_price * (0.8 + 0.4 * np.random.random()),
                    'day_of_week': date.weekday(),
                    'month': date.month,
                    'is_weekend': 1 if date.weekday() >= 5 else 0,
                    'is_holiday': 0
                })

        return pd.DataFrame(data)

    def predict_optimal_price(self, product: models.Product, sales_history: List[float], db: Session) -> Tuple[
        float, float]:
        """
        Предсказание оптимальной цены для товара

        Returns:
            Tuple[оптимальная_цена, уверенность_модели]
        """
        if not self.is_trained or self.model is None:
            print("Модель не обучена, возвращаем базовую цену")
            return product.base_price, 0.0

        self.model.eval()

        # Подготовка входных данных
        features = self.prepare_prediction_features(product, sales_history, db)

        with torch.no_grad():
            features_tensor = torch.FloatTensor(features).unsqueeze(0).to(self.config.device)
            _, price_multiplier, attention = self.model(features_tensor)

            # price_multiplier в [0, 1], преобразуем в [min_factor, max_factor]
            multiplier = price_multiplier.item()
            price_factor = self.config.min_price_factor + \
                           multiplier * (self.config.max_price_factor - self.config.min_price_factor)

            optimal_price = product.base_price * price_factor

            # Уверенность на основе внимания
            confidence = torch.mean(attention).item()

            return optimal_price, confidence

    def prepare_prediction_features(self, product, sales_history, db):
        """Подготовка признаков для предсказания"""
        now = datetime.utcnow()
        features = []

        for days_ago in range(self.config.sequence_length - 1, -1, -1):
            date = now - timedelta(days=days_ago)
            sales = sales_history[days_ago] if days_ago < len(sales_history) else 0

            features.append([
                sales,
                product.base_price,
                date.weekday(),
                date.month,
                1 if date.weekday() >= 5 else 0,
                0
            ])

        # Преобразуем в DataFrame с именами признаков перед нормализацией
        if self.scaler is not None:
            try:
                feature_names = ['sales_count', 'price', 'day_of_week', 'month', 'is_weekend', 'is_holiday']
                features_df = pd.DataFrame(features, columns=feature_names)
                features = self.scaler.transform(features_df)
            except:
                pass

        return features

    def save_model(self):
        """Сохранение модели"""
        if self.model:
            torch.save({
                'model_state_dict': self.model.state_dict(),
                'config': self.config
            }, self.model_path)
            if self.scaler:
                joblib.dump(self.scaler, self.scaler_path)
            print(f"Модель сохранена в {self.model_path}")

    def load_model(self):
        """Загрузка модели с использованием safe_globals"""
        if os.path.exists(self.model_path):
            from torch.serialization import add_safe_globals

            # Добавляем пользовательские классы в белый список
            add_safe_globals([PricingConfig])

            checkpoint = torch.load(self.model_path, map_location=self.config.device, weights_only=True)
            self.config = checkpoint.get('config', self.config)

            self.model = PricingLSTM(
                input_size=6,
                hidden_size=self.config.hidden_size,
                num_layers=self.config.num_layers,
                dropout=self.config.dropout
            ).to(self.config.device)

            self.model.load_state_dict(checkpoint['model_state_dict'])
            self.is_trained = True

            if os.path.exists(self.scaler_path):
                self.scaler = joblib.load(self.scaler_path)

            print(f"Модель загружена из {self.model_path}")
            return True
        return False

