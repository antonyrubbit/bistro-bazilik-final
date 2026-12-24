import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import db
import main
from kitchen import advance


class BistroTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(db, "DB_PATH", Path(folder) / "test.db"))
        self.clock = self.enterContext(patch.object(main, "local_now"))
        self.clock.return_value = datetime(2026, 12, 24, 12, 0, tzinfo=main.SPB_TZ)
        self.client = self.enterContext(TestClient(main.app))
        self.account = dict(name=" Иван ", email="test@example.org", password="sample1")
        self.assertEqual(self.client.post("/api/register", json=self.account).status_code, 201)
        self.order = dict(customer_name="Иван", address="Невский 1", phone="+7 (999) 123-45-67",
                          delivery_time="13:00", items=[dict(dish_id=1, quantity=30)])

    def buy(self, **changes):
        return self.client.post("/api/orders", json=self.order | changes)

    def test_quantity_and_price(self):
        self.assertEqual(self.buy(items=self.order["items"] * 2).status_code, 400)
        self.assertEqual(self.buy(items=[dict(dish_id=1, quantity=1, price=0)]).status_code, 409)
        self.assertEqual(self.client.get("/api/orders/my").json(), [])
        result = self.buy(items=self.order["items"] + [dict(dish_id=1, quantity=20)])
        self.assertEqual(result.status_code, 201)
        items = self.client.get("/api/orders/my").json()[0]["items"]
        self.assertEqual([i["quantity"] for i in items], [50])
        self.assertEqual(result.json()["total_price"], items[0]["price"] * 50)

    def test_validation(self):
        for key in ["name", "password"]:
            data = self.account | {key: " " * 10}
            self.assertEqual(self.client.post("/api/register", json=data).status_code, 422)
        for key in ["customer_name", "address", "phone"]:
            self.assertEqual(self.buy(**{key: "-" * 12 if key == "phone" else " " * 10}).status_code, 422)
        self.assertEqual(self.buy(delivery_time="14:00").status_code, 400)
        self.clock.return_value = self.clock.return_value.replace(hour=13)
        self.assertEqual(self.buy().status_code, 400)
        self.clock.return_value = self.clock.return_value.replace(hour=23)
        self.assertEqual(self.buy(delivery_time="asap").status_code, 400)

    def test_status(self):
        self.buy()
        cancel = "/api/orders/1/cancel"
        self.assertEqual(self.client.patch("/api/orders/1/status", json={"status": "В пути"}).status_code, 404)
        with TestClient(main.app) as other:
            other.post("/api/register", json=self.account | {"email": "other@example.org"})
            self.assertEqual(other.post(cancel).status_code, 409)
        self.assertEqual(self.client.post(cancel).status_code, 200)
        with self.assertRaises(ValueError):
            advance(1)
        self.buy()
        self.assertEqual(advance(2), "В пути")
        self.assertEqual(self.client.post("/api/orders/2/cancel").status_code, 409)
        self.assertEqual(advance(2), "Доставлен")
        with self.assertRaises(ValueError):
            advance(2)

    def test_sessions(self):
        with TestClient(main.app) as second:
            second.post("/api/login", json=self.account)
            self.assertEqual(second.get("/api/me").status_code, 200)
            result = self.client.post("/api/password", json=dict(current_password="sample1", new_password="sample2"))
            self.assertEqual(result.status_code, 200)
            self.assertEqual(second.get("/api/me").status_code, 401)
            self.assertEqual(self.client.post("/api/login", json=self.account).status_code, 401)
            self.account["password"] = "sample2"
            for client in (self.client, second):
                self.assertEqual(client.post("/api/login", json=self.account).status_code, 200)
            self.client.post("/api/logout-all")
            self.assertEqual(second.get("/api/me").status_code, 401)
        self.client.post("/api/login", json=self.account)
        with db.get_conn() as conn:
            conn.execute("UPDATE sessions SET created_at = datetime('now', '-8 days')")
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_reservations_and_feedback(self):
        path = "/api/reservations"
        data = dict(day="2026-12-24", slot="12:30", guests=2)
        for slot in ("10:00", "12:00", "23:00", "15:13"):
            self.assertGreaterEqual(self.client.post(path, json=data | {"slot": slot}).status_code, 400)
        self.assertEqual(self.client.post(path, json=data).status_code, 201)
        self.assertEqual(self.client.post(path, json=data).status_code, 409)
        self.assertEqual(len(self.client.get(path + "/my").json()), 1)
        self.client.post("/api/logout")
        self.client.post("/api/register", json=self.account | {"email": "other@example.org"})
        self.assertEqual(self.client.get(path + "/my").json(), [])
        message = dict(name="Иван", email="test@example.org", message="Есть детское меню?")
        self.assertEqual(self.client.post("/api/feedback", json=message).status_code, 201)
        with db.get_conn() as conn:
            self.assertEqual(conn.execute("SELECT message FROM feedback").fetchone()[0], message["message"])
