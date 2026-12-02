import os
import secrets
from datetime import date, datetime

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

import db

app = Flask(__name__)

# секретный ключ для сессий: создаётся один раз и хранится в файле
if not os.path.exists("secret.key"):
    with open("secret.key", "w") as f:
        f.write(secrets.token_hex(32))
with open("secret.key") as f:
    app.secret_key = f.read()

CLINIC = {
    "name": "ООО «Стоматология»",
    "address": "г. ________, ул. ________, д. __",
    "inn": "__________",
    "license": "№ ________ от __.__.____",
    "director": "________________",
}


# ---------- Вход в программу ----------

@app.before_request
def require_login():
    """Без входа пускаем только на страницу логина."""
    if request.endpoint not in ("login", "static") and "user" not in session:
        return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        with db.get_conn() as conn:
            u = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (request.form["username"].strip(),),
            ).fetchone()
        if u and check_password_hash(u["password_hash"], request.form["password"]):
            session["user"] = u["username"]
            session["role"] = u["role"]
            return redirect(url_for("services"))
        error = "Неверный логин или пароль"
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Прайс-лист ----------

@app.route("/")
def services():
    q = request.args.get("q", "").strip()  # текст из поиска
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM services WHERE active = 1 AND name LIKE ? ORDER BY grp, name",
            (f"%{q}%",),
        ).fetchall()
    return render_template("services.html", services=rows, q=q)


# ---------- Пациенты ----------

@app.route("/patients")
def patients():
    q = request.args.get("q", "").strip()
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM patients "
            "WHERE last_name LIKE ? OR first_name LIKE ? OR phone LIKE ? "
            "ORDER BY last_name, first_name",
            (f"%{q}%", f"%{q}%", f"%{q}%"),
        ).fetchall()
    return render_template("patients.html", patients=rows, q=q)


@app.route("/patients/new", methods=["GET", "POST"])
def patient_new():
    today = date.today().isoformat()
    if request.method == "POST":
        f = request.form
        if f["birth_date"] and f["birth_date"] > today:
            return render_template(
                "patient_form.html", today=today,
                error="Дата рождения не может быть в будущем.",
            )
        with db.get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO patients (last_name, first_name, middle_name, birth_date, phone, address) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    f["last_name"].strip(),
                    f["first_name"].strip(),
                    f["middle_name"].strip(),
                    f["birth_date"],
                    f["phone"].strip(),
                    f["address"].strip(),
                ),
            )
        return redirect(url_for("patient_card", pid=cur.lastrowid))
    return render_template("patient_form.html", today=today)


@app.route("/patients/<int:pid>")
def patient_card(pid):
    with db.get_conn() as conn:
        p = conn.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
        visits = conn.execute(
            "SELECT v.*, d.name AS doctor FROM visits v "
            "LEFT JOIN doctors d ON d.id = v.doctor_id "
            "WHERE v.patient_id = ? ORDER BY v.visit_date DESC, v.id DESC",
            (pid,),
        ).fetchall()
        appointments = conn.execute(
            "SELECT a.*, d.name AS doctor FROM appointments a "
            "LEFT JOIN doctors d ON d.id = a.doctor_id "
            "WHERE a.patient_id = ? AND a.day >= ? ORDER BY a.day, a.time",
            (pid, date.today().isoformat()),  # только предстоящие записи
        ).fetchall()
    return render_template(
        "patient_card.html", p=p, visits=visits, appointments=appointments
    )


# ---------- Врачи ----------

@app.route("/doctors", methods=["GET", "POST"])
def doctors():
    with db.get_conn() as conn:
        if request.method == "POST" and request.form["name"].strip():
            conn.execute(
                "INSERT INTO doctors (name) VALUES (?)", (request.form["name"].strip(),)
            )
        rows = conn.execute(
            "SELECT * FROM doctors WHERE active = 1 ORDER BY name"
        ).fetchall()
    return render_template("doctors.html", doctors=rows)


# ---------- Приём, чек, договор ----------

@app.route("/patients/<int:pid>/visit", methods=["GET", "POST"])
def visit_new(pid):
    with db.get_conn() as conn:
        p = conn.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
        if request.method == "POST":
            items = []
            for sid in request.form.getlist("service"):  # отмеченные галочки
                qty = int(request.form.get(f"qty_{sid}") or 1)
                s = conn.execute(
                    "SELECT * FROM services WHERE id = ?", (sid,)
                ).fetchone()
                if s and qty > 0:
                    items.append((s, qty))
            if items:
                # сумму считаем на сервере, а не в браузере: так её нельзя подделать
                total = sum(s["price"] * qty for s, qty in items)
                cur = conn.execute(
                    "INSERT INTO visits (patient_id, doctor_id, visit_date, total) VALUES (?, ?, ?, ?)",
                    (
                        pid,
                        request.form.get("doctor_id") or None,
                        request.form["visit_date"],
                        total,
                    ),
                )
                vid = cur.lastrowid
                for s, qty in items:
                    conn.execute(
                        "INSERT INTO visit_items (visit_id, service_id, name, price, qty) VALUES (?, ?, ?, ?, ?)",
                        (vid, s["id"], s["name"], s["price"], qty),
                    )
                return redirect(url_for("visit_view", vid=vid))
        services = conn.execute(
            "SELECT * FROM services WHERE active = 1 ORDER BY grp, name"
        ).fetchall()
        docs = conn.execute(
            "SELECT * FROM doctors WHERE active = 1 ORDER BY name"
        ).fetchall()
    return render_template(
        "visit_form.html",
        p=p,
        services=services,
        doctors=docs,
        today=date.today().isoformat(),
    )


@app.route("/visits/<int:vid>")
def visit_view(vid):
    with db.get_conn() as conn:
        v = conn.execute(
            "SELECT v.*, p.last_name, p.first_name, p.middle_name, d.name AS doctor "
            "FROM visits v JOIN patients p ON p.id = v.patient_id "
            "LEFT JOIN doctors d ON d.id = v.doctor_id WHERE v.id = ?",
            (vid,),
        ).fetchone()
        items = conn.execute(
            "SELECT * FROM visit_items WHERE visit_id = ?", (vid,)
        ).fetchall()
    return render_template("visit_receipt.html", v=v, items=items)


@app.route("/visits/<int:vid>/contract")
def visit_contract(vid):
    with db.get_conn() as conn:
        v = conn.execute(
            "SELECT v.*, p.last_name, p.first_name, p.middle_name, p.birth_date, "
            "p.phone, p.address, d.name AS doctor "
            "FROM visits v JOIN patients p ON p.id = v.patient_id "
            "LEFT JOIN doctors d ON d.id = v.doctor_id WHERE v.id = ?",
            (vid,),
        ).fetchone()
        items = conn.execute(
            "SELECT * FROM visit_items WHERE visit_id = ?", (vid,)
        ).fetchall()
    return render_template("contract.html", v=v, items=items, clinic=CLINIC)


# ---------- Запись на приём ----------

@app.route("/schedule")
def schedule():
    day = request.args.get("day") or date.today().isoformat()
    with db.get_conn() as conn:
        docs = conn.execute(
            "SELECT * FROM doctors WHERE active = 1 ORDER BY name"
        ).fetchall()
        rows = conn.execute(
            "SELECT * FROM appointments WHERE day = ?", (day,)
        ).fetchall()
    taken = {(a["doctor_id"], a["time"]): a for a in rows}
    return render_template(
        "schedule.html",
        day=day,
        doctors=docs,
        slots=db.SLOTS,
        taken=taken,
        today=date.today().isoformat(),
        now_time=datetime.now().strftime("%H:%M"),
    )


@app.route("/appointments/new", methods=["GET", "POST"])
def appointment_new():
    a = request.values  # данные и из ссылки, и из формы
    with db.get_conn() as conn:
        docs = conn.execute(
            "SELECT * FROM doctors WHERE active = 1 ORDER BY name"
        ).fetchall()
        pats = conn.execute(
            "SELECT * FROM patients ORDER BY last_name, first_name"
        ).fetchall()
    suggestions, error = None, None
    if request.method == "POST":
        if datetime.fromisoformat(f'{a["day"]}T{a["time"]}') < datetime.now():
            error = "Нельзя записать на прошедшее время."
        else:
            pid = a.get("patient_id") or None
            name, phone = a.get("name", "").strip(), a.get("phone", "").strip()
            if pid:  # выбран пациент из базы — берём его ФИО
                p = next(p for p in pats if str(p["id"]) == pid)
                name = f"{p['last_name']} {p['first_name']}"
                phone = phone or p["phone"]
            elif name:  # новый человек — заводим карточку автоматически
                pid = db.find_or_create_patient(name, phone)
            if db.book(int(a["doctor_id"]), a["day"], a["time"], name, phone, pid):
                return redirect(url_for("schedule", day=a["day"]))
            error = "Это время уже занято."
        suggestions = db.suggest(int(a["doctor_id"]), a["day"])  # предлагаем свободное
    return render_template(
        "appointment_form.html",
        a=a,
        doctors=docs,
        patients=pats,
        slots=db.SLOTS,
        suggestions=suggestions,
        error=error,
    )


@app.route("/appointments/<int:aid>/delete", methods=["POST"])
def appointment_delete(aid):
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT day FROM appointments WHERE id = ?", (aid,)
        ).fetchone()
        conn.execute("DELETE FROM appointments WHERE id = ?", (aid,))
    return redirect(url_for("schedule", day=row["day"]))


@app.route("/upcoming")
def upcoming():
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT a.*, d.name AS doctor FROM appointments a "
            "LEFT JOIN doctors d ON d.id = a.doctor_id "
            "WHERE a.day >= ? ORDER BY a.day, a.time",
            (date.today().isoformat(),),
        ).fetchall()
    return render_template("upcoming.html", appointments=rows)


if __name__ == "__main__":
    db.init_db()
    app.run(debug=True)
