"""SQLite by default. MySQL uses a fresh schema per test."""

import os, sqlite3, uuid
from contextlib import contextmanager
import pytest


def mysql(schema=None):
    import pymysql

    return pymysql.connect(
        host="127.0.0.1",
        port=int(os.environ["QA_MYSQL_PORT"]),
        user=os.environ.get("QA_MYSQL_USER", "root"),
        password=os.environ["QA_MYSQL_PASSWORD"],
        database=schema,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


@pytest.fixture
def database(tmp_path):
    if not os.getenv("QA_MYSQL_PORT"):
        yield tmp_path / "demo.db"
        return
    name = "qa_" + uuid.uuid4().hex
    with mysql() as admin:
        admin.cursor().execute(
            f"CREATE DATABASE {name} CHARACTER SET utf8mb4 COLLATE utf8mb4_bin"
        )
        try:
            yield name
        finally:
            admin.cursor().execute(f"DROP DATABASE {name}")


@contextmanager
def transaction(path):
    network = isinstance(path, str) and path.startswith("qa_")
    conn = mysql(path) if network else sqlite3.connect(path)
    if not network:
        conn.row_factory = sqlite3.Row

    def query(sql, *args):
        cur = conn.cursor()
        if network:
            sql = sql.replace("?", "%s").replace(
                "INTEGER PRIMARY KEY", "INTEGER PRIMARY KEY AUTO_INCREMENT"
            )
        cur.execute(sql, args)
        return cur

    try:
        if network:
            conn.begin()
        else:
            query("BEGIN IMMEDIATE")
        yield query
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def lock(q):
    # All writes follow the same lock order in both demo databases.
    q("UPDATE mutex SET n=n+1")
