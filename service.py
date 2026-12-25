import sqlite3
from contextlib import contextmanager
from flask import Flask, request


@contextmanager
def transaction(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def create_app(path):
    app = Flask(__name__)
    with transaction(path) as db:
        db.execute("CREATE TABLE product(stock INTEGER CHECK(stock>=0))")
        db.execute("INSERT INTO product VALUES(5)")
        db.execute("""CREATE TABLE orders(
            id INTEGER PRIMARY KEY, token TEXT UNIQUE, qty INTEGER, state TEXT)""")

    @app.post("/orders")
    def submit():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "invalid_body"}, 400
        token, qty = data.get("token"), data.get("qty")
        if not isinstance(token, str) or not token.strip():
            return {"error": "invalid_token"}, 400
        if type(qty) is not int or qty <= 0:
            return {"error": "invalid_qty"}, 400
        with transaction(path) as db:
            old = db.execute("SELECT * FROM orders WHERE token=?", (token,)).fetchone()
            if old:
                if old["qty"] != qty:
                    return {"error": "token_conflict"}, 409
                return dict(old), 200
            if qty > db.execute("SELECT stock FROM product").fetchone()[0]:
                return {"error": "sold_out"}, 409
            db.execute("UPDATE product SET stock=stock-?", (qty,))
            row = db.execute("INSERT INTO orders(token,qty,state) VALUES(?,?,'pending')",
                             (token, qty))
            return {"id": row.lastrowid, "token": token, "qty": qty, "state": "pending"}, 201

    @app.get("/orders/<int:oid>")
    @app.post("/orders/<int:oid>/<any(pay,cancel):action>")
    def order(oid, action=None):
        with transaction(path) as db:
            row = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
            if not row:
                return {"error": "missing"}, 404
            result = dict(row)
            if action:
                if row["state"] != "pending":
                    return {"error": "invalid_state"}, 409
                if action == "cancel":
                    db.execute("UPDATE product SET stock=stock+?", (row["qty"],))
                result["state"] = "paid" if action == "pay" else "cancelled"
                db.execute("UPDATE orders SET state=? WHERE id=?", (result["state"], oid))
            return result

    return app
