import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import bcrypt
from dotenv import load_dotenv

load_dotenv()

# Поддерживаем и DATABASE_PATH (код), и DB_PATH (README)
DB_PATH = Path(
    os.getenv("DATABASE_PATH")
    or os.getenv("DB_PATH")
    or str(Path(__file__).parent / "bistro.db")
)

SEED_DISHES = [
    ("Пицца Маргарита", "pizza", 540, "420 г", 245, "15 мин",
     "Томатный соус, моцарелла, свежий базилик.", "img/dishes/dish-1.jpg", 1),
    ("Паста Карбонара", "pasta", 490, "330 г", 290, "15 мин",
     "Спагетти, копченый бекон, сливки, желток, пармезан.", "img/dishes/dish-2.jpg", 1),
    ("Тыквенный крем-суп", "soup", 360, "300 г", 115, "10 мин",
     "Запеченная тыква, сливки, тыквенные семечки, гренки.", "img/dishes/dish-3.jpg", 1),
    ("Цезарь с курицей", "salad", 440, "260 г", 195, "10 мин",
     "Салат романо, куриное филе гриль, соус цезарь, черри.", "img/dishes/dish-4.jpg", 1),
    ("Том Ям с креветками", "soup", 590, "400 г", 140, "20 мин",
     "Острый бульон на кокосовом молоке, креветки, грибы, рис.", "img/dishes/dish-5.jpg", 1),
    ("Пицца Пепперони", "pizza", 620, "450 г", 280, "15 мин",
     "Томатный соус, моцарелла, колбаса пепперони, орегано.", "img/dishes/dish-6.jpg", 0),
    ("Пицца Четыре сыра", "pizza", 650, "430 г", 310, "15 мин",
     "Моцарелла, горгонзола, пармезан, чеддер, сливочный соус.", "img/dishes/dish-7.jpg", 0),
    ("Паста Болоньезе", "pasta", 520, "350 г", 230, "15 мин",
     "Тальятелле, томленая говядина в томатном соусе, пармезан.", "img/dishes/dish-8.jpg", 0),
    ("Греческий салат", "salad", 390, "280 г", 130, "10 мин",
     "Огурцы, томаты, болгарский перец, маслины, сыр фета.", "img/dishes/dish-9.jpg", 0),
    ("Борщ с говядиной", "soup", 340, "350 г", 110, "10 мин",
     "Насыщенный бульон, говядина, свекла, сметана и чесночная булочка.", "img/dishes/dish-10.jpg", 0),
    ("Чизкейк Нью-Йорк", "dessert", 320, "140 г", 340, "5 мин",
     "Сливочный сыр на песочной основе с ягодным соусом.", "img/dishes/dish-11.jpg", 0),
    ("Морс облепиховый", "dessert", 190, "500 мл", 45, "5 мин",
     "Натуральная облепиха, немного сахара, родниковая вода.", "img/dishes/dish-12.jpg", 0),
    ("Ризотто с белыми грибами", "pasta", 560, "320 г", 220, "20 мин",
     "Рис арборио, белые грибы, сливочное масло, пармезан.", "img/dishes/dish-13.jpg", 0),
    ("Салат с печеной свеклой", "salad", 410, "250 г", 150, "10 мин",
     "Печеная свекла, творожный сыр, рукола, грецкий орех.", "img/dishes/dish-14.jpg", 0),
    ("Тирамису домашний", "dessert", 350, "150 г", 315, "5 мин",
     "Бисквит савоярди, крем маскарпоне, эспрессо, какао.", "img/dishes/dish-15.jpg", 0),
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Создает таблицы и заполняет каталог из 15 блюд, если база пустая."""
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reservations (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                slot TEXT NOT NULL,
                guests INTEGER NOT NULL CHECK (guests BETWEEN 1 AND 12),
                UNIQUE(user_id, day, slot)
            );

            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS dishes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                weight TEXT NOT NULL,
                calories INTEGER NOT NULL,
                prep_time TEXT NOT NULL,
                description TEXT NOT NULL,
                image TEXT NOT NULL,
                is_popular INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                delivery_time TEXT NOT NULL,
                comment TEXT,
                status TEXT NOT NULL DEFAULT 'Готовится',
                total_price INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                dish_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                price INTEGER NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY (dish_id) REFERENCES dishes(id)
            );
        """)

        count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO dishes
                (name, category, price, weight, calories, prep_time, description, image, is_popular)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                SEED_DISHES,
            )

        # Поддерживаем оба варианта имён из README и кода
        demo_email = (os.getenv("DEMO_EMAIL") or os.getenv("DEMO_USER_EMAIL") or "").strip().lower()
        demo_pass = os.getenv("DEMO_PASSWORD") or os.getenv("DEMO_USER_PASSWORD") or ""
        if demo_email and demo_pass:
            exists = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
            if not exists:
                pw_hash = bcrypt.hashpw(
                    demo_pass.encode("utf-8"), bcrypt.gensalt()
                ).decode("utf-8")
                conn.execute(
                    "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                    ("Тестовый клиент", demo_email, pw_hash,
                     datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")),
                )