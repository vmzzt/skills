#!/usr/bin/env python3
"""Toy Acme Ledger orders API for the walkthrough (fictitious, in memory, local only).

Usage: demo_server.py --port N [--build b1|b2]
  b1: first implementation, no idempotency (what the finish line catches in round 1)
  b2: Idempotency-Key required; same key and same body replays the stored answer (200); same key with
      another body is rejected (422, code idempotency_key_reused); one lock stands in for the unique
      constraint of the real table.
Routes: POST /orders, GET /orders/count. Every route needs `Authorization: Bearer <DEMO_TOKEN env>`.
Binds to 127.0.0.1 only.
"""
import argparse
import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()
ORDERS, KEYS = [], {}


def problem(status, code, title):
    return status, {"type": f"https://errors.example.com/{code}", "title": title, "status": status, "code": code}


class Handler(BaseHTTPRequestHandler):
    build = "b2"

    def log_message(self, *args):
        pass

    def send(self, status, body):
        data = json.dumps(body, sort_keys=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/problem+json" if status >= 400 else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        return self.headers.get("Authorization") == f"Bearer {os.environ.get('DEMO_TOKEN', '')}"

    def do_GET(self):
        if not self.authorized():
            return self.send(*problem(401, "unauthenticated", "Missing or wrong credentials"))
        if self.path == "/orders/count":
            return self.send(200, {"count": len(ORDERS)})
        return self.send(*problem(404, "not_found", "No such route"))

    def do_POST(self):
        if not self.authorized():
            return self.send(*problem(401, "unauthenticated", "Missing or wrong credentials"))
        if self.path != "/orders":
            return self.send(*problem(404, "not_found", "No such route"))
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            body = json.loads(raw)
            assert isinstance(body.get("sku"), str) and isinstance(body.get("qty"), int) and body["qty"] > 0
        except Exception:
            return self.send(*problem(400, "invalid_body", "sku (string) and qty (positive integer) are required"))
        key = self.headers.get("Idempotency-Key")
        fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        with LOCK:
            if self.build == "b2":
                if not key:
                    return self.send(*problem(400, "idempotency_key_missing", "Idempotency-Key header is required"))
                if key in KEYS:
                    stored_fp, order = KEYS[key]
                    if stored_fp != fingerprint:
                        return self.send(*problem(422, "idempotency_key_reused", "Key already used with another body"))
                    return self.send(200, order)
            order = {"order_id": f"ord_{len(ORDERS) + 1:04d}", "sku": body["sku"], "qty": body["qty"]}
            ORDERS.append(order)
            if self.build == "b2":
                KEYS[key] = (fingerprint, order)
        return self.send(201, order)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--build", choices=["b1", "b2"], default="b2")
    a = ap.parse_args()
    Handler.build = a.build
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
