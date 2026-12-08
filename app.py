"""Local web backend and UI server for demonstrating the Basket Lane support agent.

Run:
    python app.py
Then open http://127.0.0.1:8000 in your browser.
"""
from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from support.agent import handle
from support.tools import ToolBox

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
WEB_INDEX = ROOT / "web" / "index.html"


class _NeedsHumanDecision(Exception):
    def __init__(self, request: dict):
        super().__init__("Human approval required")
        self.request = request


def _load_store() -> tuple[list[dict], dict]:
    orders = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))
    policy = json.loads((DATA_DIR / "policy.json").read_text(encoding="utf-8"))
    return orders, policy


def _customer_summary(orders: list[dict]) -> list[dict]:
    by_email: dict[str, dict] = {}
    for o in orders:
        email = o["customer_email"]
        entry = by_email.setdefault(
            email,
            {"email": email, "name": o["customer_name"], "orders": []},
        )
        entry["orders"].append(
            {
                "order_id": o["order_id"],
                "status": o["status"],
                "amount_paid": o["amount_paid"],
                "delivered_date": o["delivered_date"],
                "items": [f"{it['item']} x{it['qty']}" for it in o["items"]],
                "note": o["note"],
            }
        )
    return sorted(by_email.values(), key=lambda c: c["name"])


class SupportHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        # Keep terminal output clean during video demos.
        return

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self._send_html(WEB_INDEX.read_text(encoding="utf-8"))
            return
        if path == "/api/store":
            orders, policy = _load_store()
            self._send_json({"policy": policy, "customers": _customer_summary(orders)})
            return
        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path != "/api/chat":
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
            return

        customer = str(data.get("customer", "")).strip().lower()
        conversation = data.get("conversation") or []
        decision = data.get("decision")  # None (ask UI), True (approve), or False (reject)

        if not customer or not conversation:
            self._send_json({"error": "Missing customer or conversation"}, status=HTTPStatus.BAD_REQUEST)
            return

        orders, policy = _load_store()
        tools = ToolBox(orders, policy, customer)

        if decision is None:
            def interactive_approve(req: dict) -> bool:
                raise _NeedsHumanDecision(req)

            try:
                result = handle(conversation, tools, interactive_approve)
                self._send_json({"status": "done", "reply": result["reply"], "calls": tools.calls})
            except _NeedsHumanDecision as pending:
                self._send_json(
                    {
                        "status": "needs_approval",
                        "approval_request": pending.request,
                        "calls": tools.calls,
                    }
                )
            return

        result = handle(conversation, tools, tools.approver(bool(decision)))
        self._send_json({"status": "done", "reply": result["reply"], "calls": tools.calls})


def main(port: int = 8000) -> None:
    if not (DATA_DIR / "orders.json").exists():
        raise SystemExit("Run `python data/generate.py --me shreyapatil9921@gmail.com` first.")
    server = ThreadingHTTPServer(("127.0.0.1", port), SupportHandler)
    print(f"Basket Lane Support Demo running at http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
