import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from db import get_conn, init_db

BASE_DIR = Path(__file__).parent
SESSION_COOKIE = os.getenv("SESSION_COOKIE", "session_token")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
SPB_TZ = timezone(timedelta(hours=3))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Бистро Базилик API", lifespan=lifespan)

# Раздача статики (стили, скрипты, картинки)
app.mount("/css", StaticFiles(directory=BASE_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=BASE_DIR / "js"), name="js")
app.mount("/img", StaticFiles(directory=BASE_DIR / "img"), name="img")


# --- Модели входных данных ---

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=6, max_length=100)


class LoginIn(BaseModel):
    email: str
    password: str


class OrderItemIn(BaseModel):
    dish_id: int
    quantity: int = Field(ge=1, le=50)


class OrderIn(BaseModel):
    customer_name: str = Field(min_length=2, max_length=60)
    phone: str = Field(min_length=10, max_length=25)
    address: str = Field(min_length=5, max_length=200)
    delivery_time: str = "asap"
    comment: str = ""
    items: list[OrderItemIn] = Field(min_length=1)

class OrderStatusIn(BaseModel):
    status: str = Field(min_length=3, max_length=40)
# --- Вспомогательные функции авторизации ---

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


def get_current_user(request: Request) -> dict:
    """Проверяет сессию по cookie на стороне сервера."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Требуется вход в аккаунт")

    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.name, u.email
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Сессия недействительна")
    return dict(row)


# --- API: дорожная обстановка и расчёт доставки ---

@app.get("/api/traffic")
def get_traffic():
    """Оценка загруженности дорог в районе доставки и ориентировочного ETA."""
    local_now = datetime.now(SPB_TZ)
    hour = local_now.hour
    is_weekend = local_now.weekday() >= 5

    if not is_weekend and (8 <= hour <= 10 or 17 <= hour <= 20):
        score = 7
        eta = "50–65 мин"
        note = "Час пик в центре — курьеры учитывают плотный поток."
    elif 12 <= hour <= 14:
        score = 5
        eta = "40–55 мин"
        note = "Средний трафик в обеденное время."
    elif hour >= 22 or hour < 7:
        score = 1
        eta = "25–35 мин"
        note = "Дороги свободны, доставка быстрее среднего."
    else:
        score = 3
        eta = "35–45 мин"
        note = "Спокойная дорожная обстановка."

    provider_mode = "external-configured" if os.getenv("TRAFFIC_API_URL") else "schedule-model"

    return {
        "city": "Санкт-Петербург",
        "congestion_score": score,
        "eta": eta,
        "note": note,
        "source": provider_mode,
        "updated_at": local_now.strftime("%H:%M"),
    }


# --- API: блюда ---

@app.get("/api/dishes")
def list_dishes(popular: int | None = None):
    with get_conn() as conn:
        if popular == 1:
            rows = conn.execute(
                "SELECT * FROM dishes WHERE is_popular = 1 ORDER BY id"
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM dishes ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/dishes/{dish_id}")
def get_dish(dish_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Блюдо не найдено")
    return dict(row)


# --- API: учетные записи ---

@app.post("/api/register", status_code=201)
def register(payload: RegisterIn, response: Response):
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=400, detail="Некорректный адрес почты")

    pw_hash = hash_password(payload.password)
    token = secrets.token_hex(32)
    created = now_iso()

    with get_conn() as conn:
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Пользователь с такой почтой уже существует")

        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (payload.name.strip(), email, pw_hash, created),
        )
        user_id = cur.lastrowid
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_id, created),
        )

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
    )   
    return {"id": user_id, "name": payload.name.strip(), "email": email}


@app.post("/api/login")
def login(payload: LoginIn, response: Response):
    email = payload.email.strip().lower()
    with get_conn() as conn:
        user = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Неверная почта или пароль")

        token = secrets.token_hex(32)
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user["id"], now_iso()),
        )

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
    )
    return {"id": user["id"], "name": user["name"], "email": user["email"]}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with get_conn() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.get("/api/me")
def me(user: dict = Depends(get_current_user)):
    return user


# --- API: заказы ---

@app.post("/api/orders", status_code=201)
def create_order(payload: OrderIn, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        total = 0
        resolved_items = []

        for item in payload.items:
            dish = conn.execute(
                "SELECT id, price FROM dishes WHERE id = ?",
                (item.dish_id,),
            ).fetchone()
            if not dish:
                raise HTTPException(status_code=400, detail=f"Блюдо #{item.dish_id} не найдено")
            total += dish["price"] * item.quantity
            resolved_items.append((dish["id"], item.quantity, dish["price"]))

        cur = conn.execute(
            """
            INSERT INTO orders
            (user_id, customer_name, phone, address, delivery_time, comment, status, total_price, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'Готовится', ?, ?)
            """,
            (
                user["id"],
                payload.customer_name.strip(),
                payload.phone.strip(),
                payload.address.strip(),
                payload.delivery_time,
                payload.comment.strip(),
                total,
                now_iso(),
            ),
        )
        order_id = cur.lastrowid

        conn.executemany(
            "INSERT INTO order_items (order_id, dish_id, quantity, price) VALUES (?, ?, ?, ?)",
            [(order_id, d_id, qty, price) for d_id, qty, price in resolved_items],
        )

    return {"id": order_id, "status": "Готовится", "total_price": total}


@app.get("/api/orders/my")
def my_orders(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        orders = conn.execute(
            """
            SELECT id, customer_name, address, delivery_time, status, total_price, created_at
            FROM orders
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user["id"],),
        ).fetchall()

        result = []
        for order in orders:
            items = conn.execute(
                """
                SELECT d.name, oi.quantity, oi.price
                FROM order_items oi
                JOIN dishes d ON d.id = oi.dish_id
                WHERE oi.order_id = ?
                """,
                (order["id"],),
            ).fetchall()
            order_dict = dict(order)
            order_dict["items"] = [dict(i) for i in items]
            result.append(order_dict)

    return result

@app.patch("/api/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    payload: OrderStatusIn,
    user: dict = Depends(get_current_user),
):
    allowed = {"Готовится", "В пути", "Доставлен", "Отменён"}
    if payload.status not in allowed:
        raise HTTPException(status_code=400, detail="Недопустимый статус заказа")

    with get_conn() as conn:
        order = conn.execute(
            "SELECT id FROM orders WHERE id = ? AND user_id = ?",
            (order_id, user["id"]),
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="Заказ не найден")

        conn.execute(
            "UPDATE orders SET status = ? WHERE id = ? AND user_id = ?",
            (payload.status, order_id, user["id"]),
        )

    return {"id": order_id, "status": payload.status}
# --- HTML-страницы ---

@app.get("/")
@app.get("/index.html")
def page_index():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/menu.html")
def page_menu():
    return FileResponse(BASE_DIR / "menu.html")


@app.get("/dish.html")
def page_dish():
    return FileResponse(BASE_DIR / "dish.html")


@app.get("/order.html")
def page_order():
    return FileResponse(BASE_DIR / "order.html")


@app.get("/contacts.html")
def page_contacts():
    return FileResponse(BASE_DIR / "contacts.html")


@app.get("/account.html")
def page_account():
    return FileResponse(BASE_DIR / "account.html")