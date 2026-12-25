import logging
from threading import Thread
import pytest, requests
from werkzeug.serving import make_server
from service import create_app
from storage import database, transaction


@pytest.fixture
def api(database):
    with make_server("127.0.0.1", 0, create_app(database), threaded=True) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        tokens = {}

        def call(path, body=None, status=200, method="POST", user="alice"):
            if user and user not in tokens:
                tokens[user] = call(
                    "/login", {"user": user, "password": "demo123"}, user=None
                )["authorization"]
            if not path or path[1:2].isdigit():
                path = "/orders" + path
            with requests.Session() as session:
                session.trust_env = False
                r = session.request(
                    method,
                    f"http://127.0.0.1:{server.server_port}{path}",
                    headers={"Authorization": tokens.get(user, "")},
                    json=body,
                    timeout=8,
                )
            logging.info(
                "%s %s %s %.1fms",
                method,
                path,
                r.status_code,
                r.elapsed.total_seconds() * 1000,
            )
            assert r.status_code in (
                status if isinstance(status, tuple) else (status,)
            ), (r.status_code, r.text)
            return (r.status_code, r.json()) if isinstance(status, tuple) else r.json()

        try:
            yield call
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture
def snapshot(database):
    def read():
        with transaction(database) as q:
            stock = q("SELECT stock FROM product").fetchone()["stock"]
            rows = q("SELECT token,qty,state FROM orders ORDER BY id").fetchall()
            return stock, [(r["token"], r["qty"], r["state"]) for r in rows]

    return read
