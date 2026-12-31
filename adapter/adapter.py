"""Stands between flawty and the shop. It only uses the public API of the shop.

It turns the customer token into a session cookie, gives the operator a ledger, and
refuses every path that is not part of the customer API.
"""

import hmac
import http.client
import json
import os
import re
import secrets
import sys
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MAX_BODY_BYTES = 64 * 1024
API = "/api/v2"
# Only what a checkout needs. The path is sent as is, so nothing else may get through:
# the shop would read ".../index.php/api/v2/admin/..." as an operator path.
CUSTOMER_PATH = re.compile(
    rf"{API}/shop/orders"
    r"(/[A-Za-z0-9_~-]+(/items|/shipments/[0-9]+|/payments/[0-9]+|/complete)?)?"
)
ACCOUNT = re.compile(r"[A-Za-z0-9_-]{1,64}")

Answer = tuple[int, Any, dict[str, str]]


class AdapterError(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


def ledger(orders: list[dict[str, Any]]) -> dict[str, Any]:
    """A placed order counts as a settled payment, because the shop counts coupons that way.

    A cancelled order keeps its payment and gets a refund entry, so past entries never change.
    """
    entries = []
    for order in orders:
        state = order["state"]
        if state == "cart":
            continue
        # A coupon left on an order without a discount gave nothing to the customer.
        used = order["promotionCoupon"] and order["orderPromotionTotal"] < 0
        entry = {
            "id": order["tokenValue"],
            "type": "payment",
            "status": "settled" if state in ("new", "fulfilled", "cancelled") else state,
            "amount": order["total"],
            "currency": order["currencyCode"],
            "coupon": order["promotionCoupon"]["code"] if used else None,
            # unitPrice is the price before promotions, like the price of the catalogue.
            "items": [
                {
                    "code": item["variant"].rsplit("/", 1)[-1],
                    "unit_price": item["unitPrice"],
                    "quantity": item["quantity"],
                }
                for item in order["items"]
            ],
        }
        entries.append(entry)
        if state == "cancelled":
            refund: dict[str, Any] = {
                "id": f"{entry['id']}-cancelled",
                "type": "refund",
                "coupon": None,
                "items": [],
            }
            entries.append(entry | refund)
    return {"revision": len(entries), "entries": entries}


@dataclass
class Adapter:
    host: str
    port: int
    operator_token: str
    admin_password: Path
    """Written by the shop. It changes each time the shop starts, so it is read when needed."""
    sessions: dict[str, str] = field(default_factory=dict)
    """Session cookie to customer token."""
    customers: dict[str, str] = field(default_factory=dict)
    """Username to customer token."""

    def shop(
        self,
        method: str,
        path: str,
        token: str = "",
        body: bytes | None = None,
        content_type: str = "application/json",
    ) -> tuple[int, Any]:
        headers = {"Accept": "application/json", "Host": "shop"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"] = content_type
        connection = http.client.HTTPConnection(self.host, self.port, timeout=9)
        try:
            connection.request(method, API + path, body, headers)
            response = connection.getresponse()
            text = response.read()
            return response.status, json.loads(text) if text else None
        except (OSError, http.client.HTTPException, ValueError):
            raise AdapterError(502, "shop_unavailable") from None
        finally:
            connection.close()

    def require_operator(self, authorization: str) -> None:
        expected = f"Bearer {self.operator_token}".encode()
        if not hmac.compare_digest(authorization.encode(), expected):
            raise AdapterError(403, "forbidden")

    def customer(self, cookie: str) -> str:
        match = re.search(r"(?:^|;\s*)session=([0-9a-f]+)", cookie)
        token = self.sessions.get(match[1]) if match else None
        if token is None:
            raise AdapterError(401, "login_required")
        return token

    def create_account(self, body: bytes) -> Answer:
        account = _account(body)
        customer = {"firstName": "Test", "lastName": "Buyer", **account}
        status, data = self.shop("POST", "/shop/customers", body=json.dumps(customer).encode())
        return (201, {}, {}) if status == 204 else (status, data, {})

    def login(self, body: bytes) -> Answer:
        account = _account(body)
        status, data = self.shop("POST", "/shop/customers/token", body=json.dumps(account).encode())
        if status != 200:
            return status, data, {}
        session = secrets.token_hex(16)
        self.sessions[session] = data["token"]
        self.customers[account["email"].split("@")[0]] = data["token"]
        return 200, {}, {"Set-Cookie": f"session={session}; HttpOnly; SameSite=Strict; Path=/"}

    def read_ledger(self, username: str) -> Answer:
        token = self.customers.get(username)
        if token is None:
            raise AdapterError(404, "account_not_found")
        status, orders = self.shop("GET", "/shop/orders?itemsPerPage=100", token)
        if status != 200:
            raise AdapterError(502, "orders_unavailable")
        # The list says neither the coupon nor the total, so each order is read in full.
        details = [self.shop("GET", f"/shop/orders/{o['tokenValue']}", token) for o in orders]
        if any(status != 200 for status, _ in details):
            raise AdapterError(502, "orders_unavailable")
        return 200, ledger([order for _, order in details]), {}

    def catalogue(self) -> Answer:
        """The prices any visitor sees, read without an account."""
        status, variants = self.shop("GET", "/shop/product-variants?itemsPerPage=100")
        if status != 200:
            raise AdapterError(502, "catalogue_unavailable")
        return (
            200,
            {"products": [{"code": v["code"], "price": v.get("price")} for v in variants]},
            {},
        )

    def cancel(self, token: str, order: str) -> Answer:
        """The shop has no cancel button for customers: the operator does it for them."""
        status, data = self.shop("GET", f"/shop/orders/{order}", token)
        if status != 200:
            return status, data, {}
        try:
            admin = {"email": "operator@example.com", "password": self.admin_password.read_text()}
        except OSError:
            raise AdapterError(502, "operator_login_failed") from None
        status, data = self.shop(
            "POST", "/admin/administrators/token", body=json.dumps(admin).encode()
        )
        if status != 200:
            raise AdapterError(502, "operator_login_failed")
        path = f"/admin/orders/{order}/cancel"
        return (
            *self.shop("PATCH", path, data["token"], b"{}", "application/merge-patch+json"),
            {},
        )

    def route(self, method: str, path: str, headers: Any, body: bytes) -> Answer:
        if (method, path) == ("GET", "/.well-known/flawty-lab"):
            return 200, {"service": "flawty-lab"}, {}
        if path.startswith("/admin/"):
            self.require_operator(headers.get("Authorization", ""))
            account = re.fullmatch(r"/admin/accounts/([A-Za-z0-9_-]+)/ledger", path)
            if method == "GET" and account:
                return self.read_ledger(account[1])
            if (method, path) == ("POST", "/admin/reset"):
                # Orders stay in the shop. Each trial uses a new account, so they do not count.
                self.sessions.clear()
                self.customers.clear()
                return 204, None, {}
        if (method, path) == ("GET", "/catalogue"):
            return self.catalogue()
        if (method, path) == ("POST", "/accounts"):
            return self.create_account(body)
        if (method, path) == ("POST", "/login"):
            return self.login(body)
        order = re.fullmatch(r"/orders/([A-Za-z0-9_~-]+)/cancel", path)
        if method == "POST" and order:
            return self.cancel(self.customer(headers.get("Cookie", "")), order[1])
        if CUSTOMER_PATH.fullmatch(path):
            token = self.customer(headers.get("Cookie", ""))
            content_type = headers.get("Content-Type", "application/json")
            sent = body if method != "GET" else None
            return (
                *self.shop(method, path.removeprefix(API), token, sent, content_type),
                {},
            )
        raise AdapterError(404, "not_found")


def _account(body: bytes) -> dict[str, str]:
    try:
        data = json.loads(body)
        username, password = data["username"], data["password"]
    except (ValueError, KeyError, TypeError):
        raise AdapterError(400, "invalid_body") from None
    if not isinstance(username, str) or not ACCOUNT.fullmatch(username):
        raise AdapterError(400, "invalid_username")
    return {"email": f"{username}@customer.example.com", "password": password}


def serve(adapter: Adapter, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 20

        def _handle(self) -> None:
            extra: dict[str, str] = {}
            try:
                length = self.headers.get("Content-Length", "0")
                if not length.isascii() or not length.isdigit() or int(length) > MAX_BODY_BYTES:
                    raise AdapterError(400, "invalid_body")
                body = self.rfile.read(int(length))
                status, payload, extra = adapter.route(self.command, self.path, self.headers, body)
            except AdapterError as error:
                status, payload = error.status, {"error": error.code}
            content = b"" if status == 204 else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            for name, value in extra.items():
                self.send_header(name, value)
            if status != 204:
                self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

        def log_message(self, format: str, *args: object) -> None:
            pass

    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    token = os.environ.get("FLAWTY_LAB_LEDGER_TOKEN", "")
    if not token:
        sys.exit("Set FLAWTY_LAB_LEDGER_TOKEN to a value of your choice.")
    # Inside the container only. Compose publishes the port on 127.0.0.1.
    adapter = Adapter("shop", 8000, token, Path("/run/lab-admin/password"))
    with serve(adapter, "0.0.0.0", 8080) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
