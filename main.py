import markdown
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from database import engine, Base
from routers import users, categories, products, cart, orders, admin
from ml.scheduler import start_scheduler
import os
from dotenv import load_dotenv

load_dotenv()

# Создание таблиц в базе данных
Base.metadata.create_all(bind=engine)

app = FastAPI(title="PriceFlow Marketplace", version="1.0.0")

# Настройка CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Подключаем статические файлы и шаблоны
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Подключаем роутеры API
app.include_router(users.router, prefix="/api")
app.include_router(categories.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(cart.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


# Функция для инициализации тестовых данных
def init_test_data():
    from sqlalchemy.orm import Session
    from database import SessionLocal
    import models

    db = SessionLocal()

    # Проверяем, есть ли уже категории
    if db.query(models.Category).count() == 0:
        category_images = {
            "Электроника": "https://images.unsplash.com/photo-1550009158-9ebf69173e03",
            "Одежда": "https://images.unsplash.com/photo-1445205170230-053b83016050",
            "Дом и сад": "https://images.unsplash.com/photo-1484154218962-a197022b5858",
            "Красота": "https://images.unsplash.com/photo-1596462502278-27bfdc403348",
            "Спорт": "https://images.unsplash.com/photo-1461896836934-ffe607ba8211",
        }

        categories = [
            models.Category(name="Электроника", slug="electronics", image_url=category_images["Электроника"]),
            models.Category(name="Одежда", slug="clothing", image_url=category_images["Одежда"]),
            models.Category(name="Дом и сад", slug="home", image_url=category_images["Дом и сад"]),
            models.Category(name="Красота", slug="beauty", image_url=category_images["Красота"]),
            models.Category(name="Спорт", slug="sport", image_url=category_images["Спорт"]),
        ]
        db.add_all(categories)
        db.commit()

    # Проверяем, есть ли уже товары
    if db.query(models.Product).count() == 0:
        cat_map = {c.name: c.id for c in db.query(models.Category).all()}

        products = [
            models.Product(
                name="Беспроводные наушники Pro",
                slug="wireless-headphones-pro",
                description="Высококачественные беспроводные наушники с шумоподавлением",
                base_price=4990,
                stock=50,
                category_id=cat_map.get("Электроника"),
                image_url="https://images.unsplash.com/photo-1618366712010-f4ae9c647dcb",
                rating=4.7,
                reviews=1284,
                sales=45
            ),
            models.Product(
                name="Смарт-часы Pulse X",
                slug="smart-watch-pulse-x",
                description="Умные часы с пульсометром и GPS",
                base_price=8490,
                stock=30,
                category_id=cat_map.get("Электроника"),
                image_url="https://images.unsplash.com/photo-1434494878577-86c23bcb06b9",
                rating=4.5,
                reviews=876,
                sales=72
            ),
            models.Product(
                name="Кроссовки AirStep",
                slug="sneakers-airstep",
                description="Спортивные кроссовки для бега",
                base_price=6790,
                stock=100,
                category_id=cat_map.get("Спорт"),
                image_url="https://images.unsplash.com/photo-1542291026-7eec264c27ff",
                rating=4.8,
                reviews=2341,
                sales=156
            ),
            models.Product(
                name="Худи Oversize Cloud",
                slug="hoodie-oversize-cloud",
                description="Мягкое худи свободного кроя",
                base_price=3290,
                stock=75,
                category_id=cat_map.get("Одежда"),
                image_url="https://images.unsplash.com/photo-1556905055-8f358a7a47b2",
                rating=4.4,
                reviews=543,
                sales=89
            ),
            models.Product(
                name="Крем для лица Glow",
                slug="face-cream-glow",
                description="Увлажняющий крем для сияния кожи",
                base_price=2190,
                stock=45,
                category_id=cat_map.get("Красота"),
                image_url="https://images.unsplash.com/photo-1620916566398-39f1143ab7be",
                rating=4.9,
                reviews=1567,
                sales=198
            ),
        ]
        db.add_all(products)
        db.commit()

    db.close()


# Вызываем инициализацию при запуске
@app.on_event("startup")
def startup_event():
    init_test_data()
    # Запуск планировщика цен в фоне
    import threading
    threading.Thread(target=start_scheduler, daemon=True).start()
    print("Планировщик динамического ценообразования запущен")


# HTML страницы
@app.get("/", response_class=templates.TemplateResponse)
def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/login", response_class=templates.TemplateResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.get("/register", response_class=templates.TemplateResponse)
def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@app.get("/cart", response_class=templates.TemplateResponse)
def cart_page(request: Request):
    return templates.TemplateResponse("cart.html", {"request": request})


@app.get("/checkout", response_class=templates.TemplateResponse)
def checkout_page(request: Request):
    # Передаем публичный ключ Stripe в шаблон
    stripe_public_key = os.getenv("STRIPE_PUBLIC_KEY", "")
    return templates.TemplateResponse(
        "checkout.html",
        {
            "request": request,
            "stripe_public_key": stripe_public_key
        }
    )


@app.get("/profile", response_class=templates.TemplateResponse)
def profile_page(request: Request):
    return templates.TemplateResponse("profile.html", {"request": request})


@app.get("/order-success/{order_id}", response_class=templates.TemplateResponse)
def order_success(request: Request, order_id: int):
    return templates.TemplateResponse(
        "order_success.html",
        {
            "request": request,
            "order_id": order_id
        }
    )


# CRUD HTML страницы (для отдельных операций)
@app.get("/crud/{entity}", response_class=templates.TemplateResponse)
def crud_page(request: Request, entity: str):
    return templates.TemplateResponse("crud.html", {
        "request": request,
        "entity": entity
    })


@app.get("/crud/{entity}/add", response_class=templates.TemplateResponse)
def crud_add_page(request: Request, entity: str):
    return templates.TemplateResponse("crud_form.html", {
        "request": request,
        "entity": entity,
        "mode": "add"
    })


@app.get("/crud/{entity}/edit/{item_id}", response_class=templates.TemplateResponse)
def crud_edit_page(request: Request, entity: str, item_id: int):
    return templates.TemplateResponse("crud_form.html", {
        "request": request,
        "entity": entity,
        "mode": "edit",
        "item_id": item_id
    })


@app.get("/about", response_class=templates.TemplateResponse)
async def about_page(request: Request):
    # Читаем README.md
    readme_path = os.path.join(os.path.dirname(__file__), "README.md")

    try:
        with open(readme_path, "r", encoding="utf-8") as f:
            readme_content = f.read()

        # Конвертируем Markdown в HTML
        html_content = markdown.markdown(
            readme_content,
            extensions=['fenced_code', 'codehilite', 'tables']
        )
    except FileNotFoundError:
        html_content = "<p class='text-center py-8' style='color:#9ca3af;'>README.md не найден</p>"

    return templates.TemplateResponse(
        "about.html",
        {
            "request": request,
            "content": html_content
        }
    )
