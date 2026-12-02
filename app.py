import db
from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)


@app.route("/")
def services():
    q = request.args.get("q", "").strip()  # текст из поиска
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM services WHERE active = 1 AND name LIKE ? ORDER BY grp, name",
            (f"%{q}%",),
        ).fetchall()
    return render_template("services.html", services=rows, q=q)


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
    if request.method == "POST":
        f = request.form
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
    return render_template("patient_form.html")


@app.route("/patients/<int:pid>")
def patient_card(pid):
    with db.get_conn() as conn:
        p = conn.execute("SELECT * FROM patients WHERE id = ?", (pid,)).fetchone()
    return render_template("patient_card.html", p=p)


if __name__ == "__main__":
    db.init_db()
    app.run(debug=True)
