# Бистро «Базилик» — заказ еды из ресторана

Учебный проект по дисциплине «Введение в интернет-технологии», **вариант № 16** (группа Б: заказ и бронирование). Рубин А.А., Н255Б.

## Рабочий адрес приложения
https://bistro-bazilik-bh9u.onrender.com

## Тестовая учётная запись
Создаётся при инициализации базы данных из переменных окружения (либо регистрируется на странице `/account.html`):
- **Почта:** `demo@bazilik.ru`
- **Пароль:** `demo12345`

## Переменные окружения
Настройки вынесены из кода (шаблон — `.env.example`):
- `DATABASE_PATH` — путь к файлу SQLite (по умолчанию `bistro.db`); поддерживается также `DB_PATH`;
- `SESSION_COOKIE` — имя cookie сессии (по умолчанию `session_token`);
- `COOKIE_SECURE` — `true` для HTTPS-продакшена, иначе `false`;
- `DEMO_EMAIL`, `DEMO_PASSWORD` — параметры демо-аккаунта (поддерживаются также `DEMO_USER_EMAIL`, `DEMO_USER_PASSWORD`).

## Структура базы данных (SQLite)
Пять связанных таблиц (в `dishes` — 15 позиций):
- `users` (`id` PK, `name`, `email` UNIQUE, `password_hash`, `created_at`) — пользователи;
- `sessions` (`token` PK, `user_id` FK -> `users.id`, `created_at`) — сессии для `HttpOnly` cookie;
- `dishes` (`id` PK, `name`, `category`, `price`, `weight`, `calories`, `prep_time`, `description`, `image`, `is_popular`) — каталог;
- `orders` (`id` PK, `user_id` FK -> `users.id`, `customer_name`, `phone`, `address`, `delivery_time`, `comment`, `status`, `total_price`, `created_at`) — заказы;
- `order_items` (`id` PK, `order_id` FK -> `orders.id`, `dish_id` FK -> `dishes.id`, `quantity`, `price`) — позиции заказа.

## Запуск через Docker
1. Создайте `.env` из `.env.example`.
2. Соберите и запустите контейнер:
   ```bash
   docker build -t bistro-bazilik .
   docker run -p 8000:8000 --env-file .env bistro-bazilik

## Что реализовано по этапам

- **ПР 1 (ветка `pr1-layout`):** семантическая разметка 5 HTML-страниц, единая таблица стилей (Grid, Flexbox, адаптивность от 360 px), собственный SVG-логотип и `TZ.md`.
- **ПР 2 (ветка `pr2-js-api`):** фильтрация, сортировка и поиск в меню без перезагрузки страницы, корзина в `localStorage`, клиентская валидация форм, расчет времени доставки по текущей погоде через внешний API Open-Meteo с обработкой ошибок сети.
- **ПР 3 (ветка `pr3-backend`):** сервер на FastAPI, база данных SQLite с параметризованными запросами, регистрация и вход с хешированием паролей (`bcrypt`) и HttpOnly cookie, оформление заказов и просмотр их статуса в личном кабинете.
- **ПР 4 (ветка `pr4-deploy`):** вынос конфигурации в переменные окружения (`.env`), контейнеризация в `Dockerfile`, публикация на хостинге с поддержкой HTTPS.

## Деплой
- Адрес: https://bistro-bazilik-bh9u.onrender.com
- Платформа: Render, Docker, ветка `main`
- HTTPS: автоматический сертификат Render
- Переменные окружения: `DATABASE_PATH`, `SESSION_COOKIE`, `COOKIE_SECURE`, `DEMO_EMAIL`, `DEMO_PASSWORD`
- Примечание: на free-тарифе Render файловая система эфемерная, поэтому SQLite пересоздаётся при рестарте сервиса. Для продакшена нужен persistent disk или внешняя БД.
