import secrets
from flask import Flask, request, g
from storage import transaction, lock


def create_app(path):
    app = Flask(__name__)
    sessions = {}
    with transaction(path) as q:
        for table in (
            "mutex(n INT)",
            "product(stock INT CHECK(stock>=0))",
            "cart(owner VARCHAR(30) PRIMARY KEY,qty INT)",
            """orders(id INTEGER PRIMARY KEY,owner VARCHAR(30),token VARCHAR(64),qty INT,state VARCHAR(16),
      coupon VARCHAR(16),amount INT, UNIQUE(owner,token))""",
        ):
            q("CREATE TABLE " + table)
        q("INSERT INTO mutex VALUES(0)")
        q("INSERT INTO product VALUES(5)")

    @app.before_request
    def auth():
        if request.endpoint == "login":
            return
        g.user = sessions.get(request.headers.get("Authorization"))
        if not g.user:
            return {"error": "unauthorized"}, 401

    @app.post("/login")
    def login():
        data = request.get_json(silent=True)
        if (
            not isinstance(data, dict)
            or data.get("user") not in ("alice", "bob")
            or data.get("password") != "demo123"
        ):
            return {"error": "bad_credentials"}, 401
        key = "Bearer " + secrets.token_urlsafe(24)
        sessions[key] = data["user"]
        return {"authorization": key}

    @app.post("/logout")
    def logout():
        sessions.pop(request.headers["Authorization"], None)
        return {"ok": True}

    @app.route("/cart", methods=["GET", "PUT", "DELETE"])
    def cart():
        with transaction(path) as q:
            lock(q)
            if request.method == "GET":
                row = q("SELECT qty FROM cart WHERE owner=?", g.user).fetchone()
                return {"qty": row["qty"] if row else 0}
            if request.method == "PUT":
                body = request.get_json(silent=True)
                qty = body.get("qty") if isinstance(body, dict) else None
                if type(qty) != int or not 1 <= qty <= 5:
                    return {"error": "invalid_qty"}, 400
            q("DELETE FROM cart WHERE owner=?", g.user)
            if request.method == "PUT":
                q("INSERT INTO cart VALUES(?,?)", g.user, qty)
                return {"qty": qty}
            return {"qty": 0}

    def view(row):
        return {k: row[k] for k in ("id", "token", "qty", "state", "amount", "coupon")}

    @app.post("/checkout")
    @app.post("/orders")
    def submit():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "invalid_body"}, 400
        token, qty, coupon = data.get("token"), data.get("qty"), data.get("coupon", "")
        if (
            not isinstance(token, str)
            or not token.strip()
            or token != token.strip()
            or len(token) > 64
        ):
            return {"error": "invalid_token"}, 400
        checkout = request.path == "/checkout"
        with transaction(path) as q:
            lock(q)
            old = q(
                "SELECT * FROM orders WHERE owner=? AND token=?", g.user, token
            ).fetchone()
            if old:
                if (not checkout and old["qty"] != qty) or old["coupon"] != coupon:
                    return {"error": "token_conflict"}, 409
                return view(old)
            if checkout:
                item = q("SELECT qty FROM cart WHERE owner=?", g.user).fetchone()
                if not item:
                    return {"error": "empty_cart"}, 409
                qty = item["qty"]
            if type(qty) != int or qty <= 0:
                return {"error": "invalid_qty"}, 400
            if coupon not in ("", "SAVE10", "HALF") or (coupon == "SAVE10" and qty < 2):
                return {"error": "invalid_coupon"}, 400
            if qty > q("SELECT stock FROM product").fetchone()["stock"]:
                return {"error": "sold_out"}, 409
            amount = qty * (500 if coupon == "HALF" else 1000) - (
                1000 if coupon == "SAVE10" else 0
            )
            q("UPDATE product SET stock=stock-?", qty)
            oid = q(
                "INSERT INTO orders(owner,token,qty,state,coupon,amount) VALUES(?,?,?,'pending',?,?)",
                g.user,
                token,
                qty,
                coupon,
                amount,
            ).lastrowid
            if checkout:
                q("DELETE FROM cart WHERE owner=?", g.user)
            return view(q("SELECT * FROM orders WHERE id=?", oid).fetchone()), 201

    @app.get("/orders/<int:oid>")
    @app.post("/orders/<int:oid>/<any(pay,cancel,refund):action>")
    def order(oid, action=None):
        with transaction(path) as q:
            lock(q)
            row = q(
                "SELECT * FROM orders WHERE id=? AND owner=?", oid, g.user
            ).fetchone()
            if not row:
                return {"error": "missing"}, 404
            result = view(row)
            if action:
                source, target = {
                    "pay": ("pending", "paid"),
                    "cancel": ("pending", "cancelled"),
                    "refund": ("paid", "refunded"),
                }[action]
                if result["state"] != source:
                    return {"error": "invalid_state"}, 409
                if action != "pay":
                    q("UPDATE product SET stock=stock+?", result["qty"])
                result["state"] = target
                q("UPDATE orders SET state=? WHERE id=?", target, oid)
            return result

    return app
