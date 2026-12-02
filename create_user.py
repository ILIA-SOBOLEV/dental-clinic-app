from getpass import getpass

from werkzeug.security import generate_password_hash

import db

db.init_db()
username = input("Логин: ").strip()
password = getpass("Пароль (символы не видны при вводе): ")
role = input("Роль (admin/staff) [staff]: ").strip() or "staff"

with db.get_conn() as conn:
    conn.execute(
        "INSERT OR REPLACE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
        (username, generate_password_hash(password), role),
    )
print(f"Пользователь {username} ({role}) сохранён")
