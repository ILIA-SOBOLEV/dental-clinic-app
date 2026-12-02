"""Создаёт демо-базу demo.db с выдуманными данными для скриншотов и показа клиентам."""
import os
import random
from datetime import date, timedelta

os.environ["DENTAL_DB"] = "demo.db"

from werkzeug.security import generate_password_hash  # noqa: E402

import db  # noqa: E402

if os.path.exists(db.DB_NAME):
    os.remove(db.DB_NAME)
db.init_db()
db.import_services()
random.seed(7)

DOCTORS = ["Сидоров Роман Петрович", "Ковалёва Марина Игоревна"]
PATIENTS = [
    ("Иванова", "Анна", "Сергеевна", "1988-04-12"), ("Петров", "Дмитрий", "Олегович", "1979-11-03"),
    ("Смирнова", "Елена", "Викторовна", "1995-07-21"), ("Кузнецов", "Алексей", "Иванович", "1966-02-14"),
    ("Попова", "Ольга", "Андреевна", "2001-09-30"), ("Волков", "Сергей", "Николаевич", "1983-05-08"),
    ("Новикова", "Мария", "Павловна", "1992-12-17"), ("Морозов", "Игорь", "Александрович", "1975-03-26"),
]
with db.get_conn() as conn:
    conn.execute("INSERT INTO users (username, password_hash, role) VALUES ('demo', ?, 'admin')",
                 (generate_password_hash("demo"),))
    for d in DOCTORS:
        conn.execute("INSERT INTO doctors (name) VALUES (?)", (d,))
    for i, (last, first, middle, birth) in enumerate(PATIENTS):
        conn.execute(
            "INSERT INTO patients (last_name, first_name, middle_name, birth_date, phone, address) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (last, first, middle, birth, f"+7 900 000-{10 + i:02d}-{20 + i:02d}", f"г. Демо, ул. Примерная, д. {i + 1}"),
        )
    services = conn.execute("SELECT * FROM services WHERE price > 0").fetchall()
    for pid in range(1, len(PATIENTS) + 1):          # прошлые приёмы
        for _ in range(random.randint(1, 3)):
            day = (date.today() - timedelta(days=random.randint(5, 120))).isoformat()
            items = random.sample(services, random.randint(1, 3))
            total = sum(s["price"] for s in items)
            vid = conn.execute("INSERT INTO visits (patient_id, doctor_id, visit_date, total) VALUES (?, ?, ?, ?)",
                               (pid, random.randint(1, 2), day, total)).lastrowid
            for s in items:
                conn.execute("INSERT INTO visit_items (visit_id, service_id, name, price, qty) VALUES (?, ?, ?, ?, 1)",
                             (vid, s["id"], s["name"], s["price"]))

for i, (last, first, *_rest) in enumerate(PATIENTS):  # будущие записи из разных источников
    day = (date.today() + timedelta(days=1 + i % 3)).isoformat()
    source = ["admin", "telegram", "site"][i % 3]
    aid = db.book(1 + i % 2, day, db.SLOTS[1 + i], f"{last} {first}", f"+7 900 000-{10 + i:02d}-{20 + i:02d}",
                  patient_id=i + 1, source=source, tg_id=1000 + i if source == "telegram" else None)
    if source == "telegram" and i % 2:
        with db.get_conn() as conn:
            conn.execute("UPDATE appointments SET confirmed = 1 WHERE id = ?", (aid,))

print("Демо-база demo.db создана. Вход: логин demo, пароль demo")
