#!/usr/bin/env python3
"""
Система миграций для SQLAlchemy
"""

import sys
import os
import json
import hashlib
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import engine, Base
from sqlalchemy import inspect, text
import models


class MigrationManager:
    def __init__(self):
        self.migrations_dir = Path("migrations")
        self.migrations_dir.mkdir(exist_ok=True)
        self.ensure_migrations_table()

    def ensure_migrations_table(self):
        with engine.connect() as conn:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS migration_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name VARCHAR(255) NOT NULL,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    hash VARCHAR(64) NOT NULL
                )
            """))
            conn.commit()

    def get_current_schema(self):
        inspector = inspect(engine)
        schema = {}
        for table_name in inspector.get_table_names():
            if table_name == 'migration_history':
                continue
            columns = []
            for column in inspector.get_columns(table_name):
                col_info = {
                    'name': column['name'],
                    'type': str(column['type']),
                    'nullable': column['nullable'],
                    'primary_key': column.get('primary_key', False),
                }
                columns.append(col_info)
            schema[table_name] = {'columns': columns}
        return schema

    def get_model_schema(self):
        schema = {}
        for table_name, table in Base.metadata.tables.items():
            if table_name == 'migration_history':
                continue
            columns = []
            for column in table.columns:
                col_info = {
                    'name': column.name,
                    'type': str(column.type),
                    'nullable': column.nullable,
                    'primary_key': column.primary_key,
                }
                columns.append(col_info)
            schema[table_name] = {'columns': columns}
        return schema

    def apply_schema_changes(self):
        """Применяет изменения схемы к базе данных"""
        print("📦 Применение изменений схемы...")

        # Создаём все таблицы (без удаления существующих)
        Base.metadata.create_all(bind=engine)

        # Проверяем и добавляем отсутствующие колонки
        inspector = inspect(engine)
        model_schema = self.get_model_schema()

        for table_name, table_info in model_schema.items():
            if table_name in inspector.get_table_names():
                existing_columns = [col['name'] for col in inspector.get_columns(table_name)]
                model_columns = [col['name'] for col in table_info['columns']]

                # Находим новые колонки
                new_columns = set(model_columns) - set(existing_columns)

                for col_name in new_columns:
                    # Находим тип колонки из модели
                    for col in table_info['columns']:
                        if col['name'] == col_name:
                            col_type = col['type']
                            print(f"  ➕ Добавление колонки {table_name}.{col_name} ({col_type})")

                            # Добавляем колонку
                            with engine.connect() as conn:
                                conn.execute(
                                    text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type.split('(')[0]}"))
                                conn.commit()
                            break

        print("✅ Изменения схемы применены")

    def migrate(self, steps=None):
        applied = self.get_applied_migrations()
        migration_files = sorted(self.migrations_dir.glob("*.json"))

        if not migration_files:
            print("❌ Нет файлов миграций")
            return

        # Сначала применяем реальные изменения схемы
        self.apply_schema_changes()

        to_apply = []
        for mf in migration_files:
            with open(mf, 'r', encoding='utf-8') as f:
                migration = json.load(f)
            if migration['name'] not in applied:
                to_apply.append(mf)

        if steps:
            to_apply = to_apply[:steps]

        if to_apply:
            print(f"📦 Будет применено миграций: {len(to_apply)}")
            for mf in to_apply:
                self.apply_migration(mf)

        print(f"\n✅ Миграции применены успешно")

    def apply_migration(self, migration_file):
        with open(migration_file, 'r', encoding='utf-8') as f:
            migration = json.load(f)

        print(f"\n📦 Применение миграции: {migration['name']}")
        print(f"📝 {migration['message']}")

        model_schema = self.get_model_schema()
        model_hash = self.compute_hash(model_schema)

        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO migration_history (name, hash) VALUES (:name, :hash)"),
                {"name": migration['name'], "hash": model_hash}
            )
            conn.commit()

        print(f"✅ Миграция применена")

    def get_applied_migrations(self):
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT name FROM migration_history ORDER BY id")
            )
            return {row[0] for row in result}

    def compute_hash(self, schema):
        schema_str = json.dumps(schema, sort_keys=True, default=str)
        return hashlib.sha256(schema_str.encode()).hexdigest()[:16]

    def show_status(self):
        applied = self.get_applied_migrations()
        migration_files = sorted(self.migrations_dir.glob("*.json"))

        current_schema = self.get_current_schema()
        model_schema = self.get_model_schema()

        print("\n" + "=" * 60)
        print("СТАТУС МИГРАЦИЙ")
        print("=" * 60)

        print(f"\n📁 Директория миграций: {self.migrations_dir}")
        print(f"📊 Таблиц в БД: {len(current_schema)}")
        print(f"📋 Моделей: {len(model_schema)}")

        print(f"\n📦 Файлы миграций:")
        for mf in migration_files:
            with open(mf, 'r', encoding='utf-8') as f:
                migration = json.load(f)
            applied_mark = "✅" if migration['name'] in applied else "⏳"
            print(f"  {applied_mark} {migration['name']} - {migration['message']}")

        # Проверяем наличие новых колонок
        missing_columns = []
        for table_name, table_info in model_schema.items():
            if table_name in current_schema:
                model_cols = {col['name'] for col in table_info['columns']}
                current_cols = {col['name'] for col in current_schema[table_name]['columns']}
                missing = model_cols - current_cols
                if missing:
                    missing_columns.append(f"  ✏️ {table_name}: {', '.join(missing)}")

        if missing_columns:
            print("\n⚠️  Отсутствуют колонки в БД:")
            for col in missing_columns:
                print(col)
        else:
            print("\n✅ Схема БД соответствует моделям")


def main():
    manager = MigrationManager()

    if len(sys.argv) < 2:
        print(__doc__)
        return

    command = sys.argv[1]

    if command == "makemigrations":
        message = sys.argv[2] if len(sys.argv) > 2 else "auto_migration"
        manager.generate_migration(message)

    elif command == "migrate":
        steps = int(sys.argv[2]) if len(sys.argv) > 2 else None
        manager.migrate(steps)

    elif command == "show":
        manager.show_status()

    else:
        print(f"❌ Неизвестная команда: {command}")


if __name__ == "__main__":
    main()