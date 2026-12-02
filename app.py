import db
from flask import Flask, render_template, request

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


if __name__ == "__main__":
    db.init_db()
    app.run(debug=True)
