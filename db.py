import csv
import os
import sqlite3
from datetime import date, datetime, timedelta

# база лежит рядом с программой; DENTAL_DB=demo.db запускает демо-режим с выдуманными данными
DB_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.getenv("DENTAL_DB", "dental.db"))

SLOTS = ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS services (       -- прайс-лист
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    price REAL NOT NULL DEFAULT 0,
    grp TEXT NOT NULL DEFAULT 'Без группы',
    active INTEGER NOT NULL DEFAULT 1       -- 0 = услуга скрыта, но не удалена
);

CREATE TABLE IF NOT EXISTS patients (       -- пациенты
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    last_name TEXT NOT NULL,
    first_name TEXT NOT NULL,
    middle_name TEXT,
    birth_date TEXT,
    phone TEXT,
    address TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS doctors (        -- врачи
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS visits (         -- приёмы (история)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER REFERENCES doctors(id),
    visit_date TEXT NOT NULL,
    total REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS visit_items (    -- услуги, оказанные на приёме
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_id INTEGER NOT NULL REFERENCES visits(id),
    service_id INTEGER REFERENCES services(id),
    name TEXT NOT NULL,                     -- копия названия и цены на момент приёма,
    price REAL NOT NULL,                    -- чтобы смена прайса не меняла старые чеки
    qty INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS appointments (   -- запись на приём
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER REFERENCES patients(id),
    name TEXT,
    phone TEXT,
    doctor_id INTEGER REFERENCES doctors(id),
    day TEXT NOT NULL,
    time TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'admin',   -- admin / telegram / site
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (doctor_id, day, time)           -- база сама не даст записать двоих на одно время
);

CREATE TABLE IF NOT EXISTS users (          -- кто может входить в программу
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,            -- не сам пароль, а его хеш
    role TEXT NOT NULL DEFAULT 'staff'      -- admin / staff
);
"""


def get_conn():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row          # строки как словари: row["name"]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # новые колонки добавляем к уже существующей базе, данные не трогаем
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(appointments)")]
        if "tg_id" not in cols:
            conn.execute("ALTER TABLE appointments ADD COLUMN tg_id INTEGER")          # чат пациента в Telegram
        if "reminded" not in cols:
            conn.execute("ALTER TABLE appointments ADD COLUMN reminded INTEGER NOT NULL DEFAULT 0")
        if "confirmed" not in cols:
            conn.execute("ALTER TABLE appointments ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0")


def import_services(path="services.csv"):
    with open(path, encoding="utf-8-sig") as f, get_conn() as conn:
        rows = csv.DictReader(f, delimiter=";")
        count = 0
        for row in rows:
            conn.execute(
                "INSERT OR REPLACE INTO services (id, name, price, grp) VALUES (?, ?, ?, ?)",
                (int(row["id"]), row["name"], float(row["price"]), row["group"]),
            )
            count += 1
    return count


# ---------- Запись на приём (этими же функциями потом будут пользоваться бот и сайт) ----------

def free_times(doctor_id, day):
    """Свободные часы врача на день."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT time FROM appointments WHERE doctor_id = ? AND day = ?", (doctor_id, day)
        ).fetchall()
    busy = {r["time"] for r in rows}
    return [t for t in SLOTS if t not in busy]


def suggest(doctor_id, day, days_ahead=7):
    """Ближайшие дни со свободным временем, начиная с выбранного."""
    start = max(date.fromisoformat(day), date.today())
    result = []
    for i in range(days_ahead):
        d = (start + timedelta(days=i)).isoformat()
        free = free_times(doctor_id, d)
        if d == date.today().isoformat():                 # сегодня — только оставшиеся часы
            free = [t for t in free if t > datetime.now().strftime("%H:%M")]
        if free:
            result.append((d, free))
    return result


def book(doctor_id, day, time, name, phone, patient_id=None, source="admin", tg_id=None):
    """Записывает пациента. Возвращает номер записи или None, если время уже занято."""
    try:
        with get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO appointments (patient_id, name, phone, doctor_id, day, time, source, tg_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (patient_id, name, phone, doctor_id, day, time, source, tg_id),
            )
            return cur.lastrowid
    except sqlite3.IntegrityError:      # сработало правило UNIQUE: это время уже занято
        return None


# ---------- Напоминания и записи из Telegram ----------

def due_reminders():
    """Записи на завтра из Telegram, по которым ещё не отправлено напоминание."""
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    with get_conn() as conn:
        return conn.execute(
            "SELECT a.*, d.name AS doctor FROM appointments a "
            "LEFT JOIN doctors d ON d.id = a.doctor_id "
            "WHERE a.tg_id IS NOT NULL AND a.reminded = 0 AND a.day = ?",
            (tomorrow,),
        ).fetchall()


def mark_reminded(appointment_id):
    with get_conn() as conn:
        conn.execute("UPDATE appointments SET reminded = 1 WHERE id = ?", (appointment_id,))


def tg_appointments(tg_id):
    """Предстоящие записи пациента по его Telegram."""
    with get_conn() as conn:
        return conn.execute(
            "SELECT a.*, d.name AS doctor FROM appointments a "
            "LEFT JOIN doctors d ON d.id = a.doctor_id "
            "WHERE a.tg_id = ? AND a.day >= ? ORDER BY a.day, a.time",
            (tg_id, date.today().isoformat()),
        ).fetchall()


def tg_get(appointment_id, tg_id):
    """Запись, только если она принадлежит этому пациенту (чужую отменить нельзя)."""
    with get_conn() as conn:
        return conn.execute(
            "SELECT a.*, d.name AS doctor FROM appointments a "
            "LEFT JOIN doctors d ON d.id = a.doctor_id WHERE a.id = ? AND a.tg_id = ?",
            (appointment_id, tg_id),
        ).fetchone()


def tg_confirm(appointment_id, tg_id):
    with get_conn() as conn:
        conn.execute("UPDATE appointments SET confirmed = 1 WHERE id = ? AND tg_id = ?",
                     (appointment_id, tg_id))


def tg_cancel(appointment_id, tg_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM appointments WHERE id = ? AND tg_id = ?", (appointment_id, tg_id))


def _digits(phone):
    """Только последние 10 цифр: +7 900 000-00-00 и 89000000000 — один номер."""
    return "".join(c for c in (phone or "") if c.isdigit())[-10:]


def find_or_create_patient(name, phone):
    """Находит пациента по телефону и фамилии, иначе создаёт нового. Возвращает id."""
    parts = name.split()
    last = parts[0] if parts else "Без имени"
    first = parts[1] if len(parts) > 1 else ""
    middle = " ".join(parts[2:]) or None
    with get_conn() as conn:
        if _digits(phone):
            for p in conn.execute("SELECT id, last_name, phone FROM patients"):
                if _digits(p["phone"]) == _digits(phone) and p["last_name"].lower() == last.lower():
                    return p["id"]
        cur = conn.execute(
            "INSERT INTO patients (last_name, first_name, middle_name, phone) VALUES (?, ?, ?, ?)",
            (last, first, middle, phone),
        )
        return cur.lastrowid


if __name__ == "__main__":
    init_db()
    print("Таблицы созданы")
    print("Загружено услуг:", import_services())
