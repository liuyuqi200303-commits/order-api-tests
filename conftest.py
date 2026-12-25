import sqlite3
from contextlib import closing
from threading import Thread

import pytest
import requests
from werkzeug.serving import make_server
from service import create_app


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "orders.db"


@pytest.fixture
def api(db_path):
    server = make_server("127.0.0.1", 0, create_app(db_path), threaded=True)
    thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()

    def call(path, body=None, status=200, method="POST"):
        with requests.Session() as session:
            session.trust_env = False
            r = session.request(method, f"http://127.0.0.1:{server.server_port}/orders{path}",
                                json=body, timeout=8)
        assert r.status_code in (status if isinstance(status, tuple) else (status,)), (r.status_code, r.text)
        if isinstance(status, tuple):
            return r.status_code, r.json()
        return r.json()

    try:
        yield call
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture
def snapshot(db_path):
    def read():
        with closing(sqlite3.connect(db_path)) as db:
            stock = db.execute("SELECT stock FROM product").fetchone()[0]
            rows = db.execute("SELECT token,qty,state FROM orders ORDER BY id").fetchall()
            return stock, rows
    return read


