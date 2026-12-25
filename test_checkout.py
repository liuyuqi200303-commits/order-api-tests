from pathlib import Path
import yaml, pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

cases = yaml.safe_load(
    Path(__file__).with_name("cases.yaml").read_text(encoding="utf8")
)


@pytest.mark.parametrize("qty,coupon,amount", cases["prices"])
def test_coupon(api, snapshot, qty, coupon, amount):
    body = {"qty": qty, "coupon": coupon, "token": "x"}
    if amount is None:
        assert api("", body, 400) == {"error": "invalid_coupon"}
        assert snapshot() == (5, [])
    else:
        order = api("", body, 201)
        assert order["amount"] == amount and order["coupon"] == coupon
        assert api("/1", method="GET") == order
        assert snapshot() == (5 - qty, [("x", qty, "pending")])


@pytest.mark.parametrize("qty", cases["cart_errors"])
def test_invalid_cart(api, qty):
    api("/cart", {"qty": 2}, method="PUT")
    assert api("/cart", {"qty": qty}, 400, "PUT") == {"error": "invalid_qty"}
    assert api("/cart", method="GET") == {"qty": 2}


@pytest.mark.parametrize("qty", [1, 2, 3, 4, 5])
def test_cart_checkout(api, snapshot, qty):
    api("/cart", {"qty": qty}, method="PUT")
    assert api("/cart", method="GET", user="bob") == {"qty": 0}
    body = {"token": "x", "coupon": "HALF"}
    order = api("/checkout", body, 201)
    assert order["amount"] == qty * 500
    assert api("/cart", method="GET") == {"qty": 0}
    assert api("/checkout", body) == order
    assert snapshot() == (5 - qty, [("x", qty, "pending")])


@pytest.mark.parametrize("qty", [1, 2, 3, 4, 5])
def test_refund(api, snapshot, qty):
    api("", {"qty": qty, "token": "x"}, 201)
    assert api("/1/refund", status=409)["error"] == "invalid_state"
    api("/1/pay")
    assert api("/1/refund")["state"] == "refunded"
    assert api("/1/refund", status=409)["error"] == "invalid_state"
    assert snapshot() == (5, [("x", qty, "refunded")])


@pytest.mark.parametrize(
    "route,method",
    [("/1", "GET"), ("/1/pay", "POST"), ("/1/cancel", "POST"), ("/1/refund", "POST")],
)
def test_ownership(api, snapshot, route, method):
    api("", {"qty": 2, "token": "x"}, 201)
    assert api(route, status=404, method=method, user="bob") == {"error": "missing"}
    assert snapshot() == (3, [("x", 2, "pending")])


@pytest.mark.parametrize(
    "route,method",
    [
        ("/orders", "POST"),
        ("/cart", "PUT"),
        ("/cart", "DELETE"),
        ("/cart", "GET"),
        ("/1", "GET"),
        ("/checkout", "POST"),
        ("/1/pay", "POST"),
        ("/logout", "POST"),
    ],
)
def test_logout(api, route, method):
    api("/logout")
    assert api(route, status=401, method=method) == {"error": "unauthorized"}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"user": "alice"},
        {"user": "alice", "password": "bad"},
        {"user": "guest", "password": "demo123"},
    ],
)
def test_login(api, body):
    assert api("/login", body, 401, user=None) == {"error": "bad_credentials"}


def test_delete(api):
    api("/cart", {"qty": 2}, method="PUT")
    assert api("/cart", method="DELETE") == {"qty": 0}
    assert api("/checkout", {"token": "x"}, 409)["error"] == "empty_cart"


def test_preserve_cart(api, snapshot):
    api("/cart", {"qty": 5}, method="PUT")
    api("", {"token": "y", "qty": 1}, 201, user="bob")
    assert api("/checkout", {"token": "x"}, 409)["error"] == "sold_out"
    assert api("/cart", method="GET") == {"qty": 5}
    assert snapshot() == (4, [("y", 1, "pending")])


def test_concurrent_retries(api, snapshot):
    api("/cart", method="GET")
    gate = Barrier(5, timeout=8)

    def retry(_):
        gate.wait()
        return api("", {"token": "x", "qty": 2}, (200, 201))

    with ThreadPoolExecutor(5) as pool:
        responses = list(pool.map(retry, range(5)))
    assert sorted(code for code, _ in responses) == [200] * 4 + [201]
    assert {row["id"] for _, row in responses} == {1}
    assert snapshot() == (3, [("x", 2, "pending")])
