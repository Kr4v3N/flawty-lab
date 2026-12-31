import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

from adapter.adapter import Adapter, ledger, serve

TOKEN = "operator-token"
ORDER = {
    "tokenValue": "abc",
    "state": "new",
    "checkoutState": "completed",
    "total": 8933,
    "currencyCode": "EUR",
    "promotionCoupon": {"code": "WELCOME10"},
    "orderPromotionTotal": -968,
    "items": [
        {
            "variant": "/api/v2/shop/product-variants/MUG-variant-0",
            "quantity": 2,
            "unitPrice": 4840,
            "discountedUnitPrice": 4356,
        }
    ],
}


def test_a_payment_lists_its_lines_before_any_discount() -> None:
    assert ledger([ORDER])["entries"][0]["items"] == [
        {"code": "MUG-variant-0", "unit_price": 4840, "quantity": 2}
    ]


def test_a_refund_has_no_lines() -> None:
    assert ledger([ORDER | {"state": "cancelled"}])["entries"][1]["items"] == []


def test_a_placed_order_is_a_settled_payment() -> None:
    assert ledger([ORDER]) == {
        "revision": 1,
        "entries": [
            {
                "id": "abc",
                "type": "payment",
                "status": "settled",
                "amount": 8933,
                "currency": "EUR",
                "coupon": "WELCOME10",
                "items": [{"code": "MUG-variant-0", "unit_price": 4840, "quantity": 2}],
            }
        ],
    }


@pytest.mark.parametrize(
    "change", [{"promotionCoupon": None}, {"orderPromotionTotal": 0}], ids=["none", "no discount"]
)
def test_only_a_coupon_that_gave_a_discount_counts(change: dict[str, Any]) -> None:
    assert ledger([ORDER | change])["entries"][0]["coupon"] is None


def test_a_cart_is_not_a_payment() -> None:
    cart = ORDER | {"state": "cart", "checkoutState": "addressed"}
    assert ledger([cart]) == {"revision": 0, "entries": []}


def test_a_cancelled_order_adds_a_refund() -> None:
    result = ledger([ORDER | {"state": "cancelled"}])
    assert [(e["id"], e["type"], e["amount"]) for e in result["entries"]] == [
        ("abc", "payment", 8933),
        ("abc-cancelled", "refund", 8933),
    ]
    assert result["revision"] == 2


def test_an_unknown_order_state_is_reported_as_is() -> None:
    assert ledger([ORDER | {"state": "mystery"}])["entries"][0]["status"] == "mystery"


class FakeShop(BaseHTTPRequestHandler):
    calls: ClassVar[list[tuple[str, str, str | None]]] = []

    emails: ClassVar[list[str]] = []

    admin_logins: ClassVar[list[dict[str, str]]] = []

    def _handle(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if b'"email"' in body:
            self.emails.append(json.loads(body)["email"])
        self.calls.append((self.command, self.path, self.headers.get("Authorization")))
        status = 200
        payload: Any = {}
        if self.path == "/api/v2/shop/customers":
            status = 204
        elif self.path.endswith("/customers/token"):
            payload = {"token": "customer-jwt"}
        elif self.path.endswith("/administrators/token"):
            self.admin_logins.append(json.loads(body))
            payload = {"token": "admin-jwt"}
        elif self.path == "/api/v2/shop/orders?itemsPerPage=100":
            # As in the real shop, the list says neither the coupon nor the total.
            payload = [{"tokenValue": "abc", "state": "new"}]
        elif self.path == "/api/v2/shop/orders/abc":
            payload = ORDER
        elif self.path == "/api/v2/shop/product-variants?itemsPerPage=100":
            payload = [
                {"code": "MUG-variant-0", "price": 4840, "originalPrice": 5000},
                {"code": "NOT-FOR-SALE"},
            ]
        elif self.path == "/api/v2/shop/orders/theirs":
            status = 404
        answer = b"" if status == 204 else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    do_GET = do_POST = do_PATCH = do_PUT = _handle

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def admin_password(tmp_path: Path) -> Path:
    path = tmp_path / "admin-password"
    path.write_text("first-password")
    return path


@pytest.fixture
def port(admin_password: Path) -> Iterator[int]:
    FakeShop.calls = []
    FakeShop.admin_logins = []
    shop = ThreadingHTTPServer(("127.0.0.1", 0), FakeShop)
    adapter = serve(
        Adapter("127.0.0.1", shop.server_address[1], TOKEN, admin_password), "127.0.0.1", 0
    )
    for server in (shop, adapter):
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield adapter.server_address[1]
    for server in (shop, adapter):
        server.shutdown()
        server.server_close()


def call(
    port: int, method: str, path: str, body: Any = None, **headers: str
) -> tuple[int, Any, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            text = response.read()
            return response.status, json.loads(text or b"null"), response.headers
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null"), error.headers


ACCOUNT = {"username": "ana", "password": "secret-password"}


def log_in(port: int) -> str:
    assert call(port, "POST", "/accounts", ACCOUNT)[0] == 201
    status, _, headers = call(port, "POST", "/login", ACCOUNT)
    assert status == 200
    return str(headers["Set-Cookie"]).split(";")[0]


def test_the_customer_token_stays_in_the_adapter(port: int) -> None:
    cookie = log_in(port)
    assert "customer-jwt" not in cookie
    call(port, "GET", "/api/v2/shop/orders/abc", Cookie=cookie)
    assert FakeShop.calls[-1] == ("GET", "/api/v2/shop/orders/abc", "Bearer customer-jwt")


@pytest.mark.parametrize(
    "path",
    [
        "/api/v2/admin/orders",
        "/api/v2/shop/../admin/orders",
        "/api/v2/shop/%2e%2e/admin/orders",
        "/api/v2/shop/index.php/api/v2/admin/orders",
        "/api/v2/shop/public/index.php/api/v2/admin/orders",
        "/api/v2/shop/customers/token",
        "/api/v2/shop/orders/abc?state=new",
        "/admin/login",
        "/",
    ],
)
def test_only_the_customer_api_is_reachable(port: int, path: str) -> None:
    cookie = log_in(port)
    before = len(FakeShop.calls)
    assert call(port, "GET", path, Cookie=cookie)[0] in (403, 404)
    assert len(FakeShop.calls) == before


def test_a_customer_cannot_take_the_email_of_the_operator(port: int) -> None:
    account = {**ACCOUNT, "username": "operator"}
    call(port, "POST", "/accounts", account)
    assert FakeShop.emails[-1] == "operator@customer.example.com"


def test_the_ledger_needs_the_operator_token(port: int) -> None:
    log_in(port)
    path = "/admin/accounts/ana/ledger"
    assert call(port, "GET", path)[0] == 403
    assert call(port, "GET", path, Authorization="Bearer wrong")[0] == 403
    status, data, _ = call(port, "GET", path, Authorization=f"Bearer {TOKEN}")
    assert (status, data["entries"][0]["coupon"]) == (200, "WELCOME10")


def test_a_customer_cancels_only_their_own_orders(port: int) -> None:
    assert call(port, "POST", "/orders/abc/cancel")[0] == 401
    cookie = log_in(port)
    assert call(port, "POST", "/orders/theirs/cancel", Cookie=cookie)[0] == 404
    assert not any("/admin/" in path for _, path, _ in FakeShop.calls)
    assert call(port, "POST", "/orders/abc/cancel", Cookie=cookie)[0] == 200
    assert FakeShop.calls[-1] == ("PATCH", "/api/v2/admin/orders/abc/cancel", "Bearer admin-jwt")


def test_the_catalogue_gives_the_prices_of_the_shop(port: int) -> None:
    status, data, _ = call(port, "GET", "/catalogue")
    assert (status, data) == (
        200,
        {
            "products": [
                {"code": "MUG-variant-0", "price": 4840},
                {"code": "NOT-FOR-SALE", "price": None},
            ]
        },
    )
    # Read as a visitor: no customer can change what it says.
    assert FakeShop.calls[-1][2] is None


def test_the_admin_password_follows_each_restart_of_the_shop(
    port: int, admin_password: Path
) -> None:
    cookie = log_in(port)
    for password in ("first-password", "second-password"):
        admin_password.write_text(password)
        assert call(port, "POST", "/orders/abc/cancel", Cookie=cookie)[0] == 200
        assert FakeShop.admin_logins[-1]["password"] == password


def test_without_an_admin_password_nothing_is_cancelled(port: int, admin_password: Path) -> None:
    cookie = log_in(port)
    admin_password.unlink()
    status, data, _ = call(port, "POST", "/orders/abc/cancel", Cookie=cookie)
    assert (status, data) == (502, {"error": "operator_login_failed"})
    assert not any("/admin/" in path for _, path, _ in FakeShop.calls)


def test_the_marker_is_public(port: int) -> None:
    assert call(port, "GET", "/.well-known/flawty-lab")[1] == {"service": "flawty-lab"}


def test_reset_forgets_the_sessions(port: int) -> None:
    cookie = log_in(port)
    assert call(port, "POST", "/admin/reset")[0] == 403
    assert call(port, "POST", "/admin/reset", Authorization=f"Bearer {TOKEN}")[0] == 204
    assert call(port, "GET", "/api/v2/shop/orders/abc", Cookie=cookie)[0] == 401
