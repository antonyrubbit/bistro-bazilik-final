import re
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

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

SESSION_SECONDS = 7 * 86400
DELIVERY_SLOTS = ("13:00", "18:00", "20:00")


class Form(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class RegisterIn(Form):
    name: str = Field(min_length=2, max_length=60)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=6, max_length=100)


class LoginIn(Form):
    email: str
    password: str


class OrderItemIn(BaseModel):
    dish_id: int = Field(strict=True, gt=0, le=2**63-1)
    price: int | None = None
    quantity: int = Field(strict=True, ge=1, le=50)


class OrderIn(Form):
    customer_name: str = Field(min_length=2, max_length=60)
    phone: str = Field(min_length=10, max_length=25)
    address: str = Field(min_length=5, max_length=200)
    delivery_time: str = "asap"
    comment: str = ""
    items: list[OrderItemIn] = Field(min_length=1)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        if not re.fullmatch(r"[+]?[0-9 ()-]+", value) or not 10 <= len(re.findall("[0-9]", value)) <= 15:
            raise ValueError("Укажите телефон с 10–15 цифрами")
        return value


class PasswordIn(Form):
    current_password: str
    new_password: str = Field(min_length=6, max_length=100)


class ReservationIn(Form):
    day: date
    slot: str = Field(pattern=r"^(1[0-9]|2[0-2]):(00|30)$")
    guests: int = Field(strict=True, ge=1, le=12)


class FeedbackIn(Form):
    name: str = Field(min_length=2, max_length=60)
    email: str = Field(max_length=120, pattern=r"^[^@\s]+@[^@\s]+$")
    message: str = Field(min_length=10, max_length=3000)


def local_now():
    return datetime.now(SPB_TZ)


@app.get("/api/schedule")
def schedule():
    now = local_now()
    clock = now.strftime("%H:%M")
    slots = [slot for slot in DELIVERY_SLOTS if clock < slot < "23:00" and slot >= "10:00"]
    if "10:00" <= clock < "23:00":
        slots.insert(0, "asap")
    return {"day": now.date().isoformat(), "slots": slots}


# --- Вспомогательные функции авторизации ---

def hash_password(password: str) -> str:
    if len(password.encode()) > 72:
        raise HTTPException(400, "Пароль должен занимать не более 72 байт UTF-8")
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
            WHERE s.token = ? AND datetime(s.created_at) > datetime('now', ?)
            """,
            (token, f"-{SESSION_SECONDS} seconds"),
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
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
    )
    return {"id": user_id, "name": payload.name.strip(), "email": email}


@app.post("/api/login")
def login(payload: LoginIn, response: Response):
    email = payload.email.strip().lower()
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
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
        max_age=SESSION_SECONDS,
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


@app.post("/api/logout-all")
def logout_all(response: Response, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.post("/api/password")
def change_password(payload: PasswordIn, response: Response, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()
        if not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(400, "Неверный текущий пароль")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                     (hash_password(payload.new_password), user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@app.post("/api/feedback", status_code=201)
def feedback(payload: FeedbackIn):
    with get_conn() as conn:
        conn.execute("INSERT INTO feedback(name,email,message,created_at) VALUES (?,?,?,?)",
                     (payload.name, payload.email, payload.message, now_iso()))
    return {"ok": True}


@app.post("/api/reservations", status_code=201)
def reserve(payload: ReservationIn, user: dict = Depends(get_current_user)):
    now = local_now()
    if (payload.day, payload.slot) <= (now.date(), now.strftime("%H:%M")):
        raise HTTPException(400, "Выберите будущее время по Санкт-Петербургу")
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO reservations(user_id, day, slot, guests) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id, day, slot) DO NOTHING",
            (user["id"], payload.day.isoformat(), payload.slot, payload.guests),
        )
        if not cur.rowcount:
            raise HTTPException(409, "У вас уже есть бронь на это время")
    return {"id": cur.lastrowid}


@app.get("/api/reservations/my")
def reservations(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        rows = conn.execute("SELECT id, day, slot, guests FROM reservations "
                            "WHERE user_id = ? ORDER BY day, slot", (user["id"],))
        return [dict(row) for row in rows]


# --- API: заказы ---

@app.post("/api/orders", status_code=201)
def create_order(payload: OrderIn, user: dict = Depends(get_current_user)):
    if payload.delivery_time not in schedule()["slots"]:
        raise HTTPException(400, "Выберите доступное время доставки. Работаем с 10:00 до 23:00 МСК")
    quantities = {}
    prices = {}
    for item in payload.items:
        key = item.dish_id
        quantities[key] = quantities.get(key, 0) + item.quantity
        if quantities[key] > 50:
            raise HTTPException(400, "Не более 50 порций одного блюда")
        if item.price is not None:
            prices.setdefault(key, set()).add(item.price)

    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        total = 0
        resolved_items = []
        for key, quantity in quantities.items():
            dish = conn.execute("SELECT price FROM dishes WHERE id = ?", (key,)).fetchone()
            if not dish:
                raise HTTPException(400, f"Блюдо #{key} не найдено")
            if key in prices and prices[key] != {dish["price"]}:
                raise HTTPException(409, "Цены изменились")
            total += dish["price"] * quantity
            resolved_items.append((key, quantity, dish["price"]))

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



@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: int, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE orders SET status = 'Отменён' "
            "WHERE id = ? AND user_id = ? AND status = 'Готовится'",
            (order_id, user["id"]),
        )
        if not cur.rowcount:
            raise HTTPException(409, "Можно отменить только свой готовящийся заказ")
    return {"id": order_id, "status": "Отменён"}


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