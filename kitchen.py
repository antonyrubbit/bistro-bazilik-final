"""Перевод заказа на следующий этап сотрудником с доступом к базе бистро."""
import argparse

from db import get_conn


def advance(order_id: int) -> str:
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise ValueError("Заказ не найден")
        status = {"Готовится": "В пути", "В пути": "Доставлен"}.get(row["status"])
        if not status:
            raise ValueError("Заказ уже завершён или отменён")
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    return status


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("order_id", type=int)
    args = parser.parse_args()
    try:
        print(advance(args.order_id))
    except ValueError as exc:
        parser.error(str(exc))
