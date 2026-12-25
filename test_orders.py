from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


def buy(api, qty=2, token="A", status=201):
    return api("", {"token": token, "qty": qty}, status)


@pytest.mark.parametrize("qty", [1, 4, 5])
def test_create_and_read(api, snapshot, qty):
    row = buy(api, qty)
    assert row == {
        "id": 1,
        "qty": qty,
        "token": "A",
        "state": "pending",
        "amount": qty * 1000,
        "coupon": "",
    }
    assert api("/1", method="GET") == row
    assert snapshot() == (5 - qty, [("A", qty, "pending")])


@pytest.mark.parametrize("qty", [0, -1, 1.5, "2", True, None, [], {}])
def test_invalid_quantity(api, snapshot, qty):
    assert buy(api, qty, status=400) == {"error": "invalid_qty"}
    assert snapshot() == (5, [])


@pytest.mark.parametrize(
    "body,error",
    [
        ([], "invalid_body"),
        ({"token": "A"}, "invalid_qty"),
        ({"qty": 1}, "invalid_token"),
        ({"token": " ", "qty": 1}, "invalid_token"),
        ({"token": 1, "qty": 1}, "invalid_token"),
    ],
)
def test_payload(api, snapshot, body, error):
    assert api("", body, 400) == {"error": error}
    assert snapshot() == (5, [])


@pytest.mark.parametrize("used", [0, 2, 5])
def test_shortage(api, snapshot, used):
    if used:
        buy(api, used)
    before = snapshot()
    assert buy(api, 6 - used, "B", 409) == {"error": "sold_out"}
    assert snapshot() == before


@pytest.mark.parametrize(
    "action,state,stock", [("pay", "paid", 3), ("cancel", "cancelled", 5)]
)
@pytest.mark.parametrize("retry", ["pay", "cancel"])
def test_transitions(api, snapshot, action, state, stock, retry):
    row = buy(api)
    row["state"] = state
    assert api("/1/" + action) == row
    assert api("/1/" + retry, status=409) == {"error": "invalid_state"}
    assert api("/1", method="GET") == row
    assert snapshot() == (stock, [("A", 2, state)])


@pytest.mark.parametrize(
    "path,method", [("/9", "GET"), ("/9/pay", "POST"), ("/9/cancel", "POST")]
)
def test_missing(api, snapshot, path, method):
    assert api(path, status=404, method=method) == {"error": "missing"}
    assert snapshot() == (5, [])


@pytest.mark.parametrize("action", [None, "pay", "cancel"])
def test_replay(api, snapshot, action):
    row = buy(api)
    if action:
        row = api("/1/" + action)
    before = snapshot()
    assert buy(api, status=200) == row
    assert buy(api, 3, status=409) == {"error": "token_conflict"}
    assert snapshot() == before


def test_last_item(api, snapshot):
    buy(api, 4)
    gate = Barrier(2, timeout=5)

    def race(token):
        gate.wait()
        return buy(api, 1, token, (201, 409))

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(race, ["B", "C"]))
    assert sorted(code for code, _ in results) == [201, 409]
    assert (409, {"error": "sold_out"}) in results
    winner = next(row for code, row in results if code == 201)
    assert winner["token"] in ("B", "C")
    assert snapshot() == (0, [("A", 4, "pending"), (winner["token"], 1, "pending")])
