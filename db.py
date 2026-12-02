import csv
import sqlite3

DB_NAME = "dental.db"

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
"""


def get_conn():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row  # строки как словари: row["name"]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)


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


if __name__ == "__main__":
    init_db()
    print("Таблицы созданы")
    print("Загружено услуг:", import_services())
