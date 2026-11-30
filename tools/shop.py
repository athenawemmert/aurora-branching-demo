# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "psycopg[binary]==3.2.3",
#     "boto3==1.35.99",
# ]
# ///
"""A small storefront for the fake shop, so the demo has something to look at.

Read-only. Shows live orders and customers from production or a branch,
as the admin (real values) or as app_dev (masked values).

Usage (run from this folder):
  uv run shop.py              # http://127.0.0.1:8088
  uv run shop.py --port 9000

Listens on 127.0.0.1 only. If you run it on a remote machine, forward the port over SSH. Never change the bind to 0.0.0.0.
"""

import argparse
import datetime
import decimal
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import psycopg

import config
import demo

HERE = Path(__file__).parent
BIND = "127.0.0.1"  # loopback only, on purpose
# Only production or a branch endpoint of the demo cluster, never an arbitrary host.
BRANCH_HOST = re.compile(r"^[a-z0-9]+\.branch\.[a-z0-9-]+\.rds\.amazonaws\.com$")
VIEWERS = {"postgres", "app_dev"}
# Drop your own photos in photos/ named like banana-bread.jpg to replace the drawings.
BAKES = {"banana-bread", "pumpkin-bread", "chocolate-chip-cookies", "snickerdoodles",
         "blueberry-muffins", "brookies", "churros", "mexican-wedding-cakes"}
PHOTO_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}

_conns: dict[str, psycopg.Connection] = {}
_lock = threading.Lock()


def allowed_host(host: str) -> bool:
    return host == config.prod_host() or bool(BRANCH_HOST.match(host))


def connection(host: str) -> psycopg.Connection:
    """One cached admin connection per host. Viewing as app_dev uses SET ROLE."""
    conn = _conns.get(host)
    if conn is None or conn.closed:
        args = SimpleNamespace(**{**demo.DEFAULTS, "host": host, "user": "postgres"})
        conn = demo.connect(args)
        _conns[host] = conn
    return conn


def to_json(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return value


def snapshot(host: str, viewer: str) -> dict:
    with _lock:
        try:
            return _snapshot(connection(host), host, viewer)
        except psycopg.Error:
            _conns.pop(host, None)  # drop a dead connection and retry once
            return _snapshot(connection(host), host, viewer)


def _snapshot(conn, host, viewer) -> dict:
    conn.execute("RESET ROLE")
    cols = [r[0] for r in conn.execute(
        "SELECT attname FROM pg_attribute WHERE attrelid = 'orders'::regclass "
        "AND attnum > 0 AND NOT attisdropped ORDER BY attnum"
    ).fetchall()]
    total_col = "order_total_cents" if "order_total_cents" in cols else "order_total"
    points = "loyalty_points" if "loyalty_points" in cols else "NULL"
    total_expr = f"{total_col} / 100.0" if total_col == "order_total_cents" else total_col

    if viewer == "app_dev":
        conn.execute("SET ROLE app_dev")
    try:
        orders = conn.execute(
            f"SELECT order_id, customer_id, status, {total_expr} AS total, {points} AS points, created_at "
            "FROM orders ORDER BY order_id DESC LIMIT 12"
        ).fetchall()
        customers = conn.execute(
            "SELECT customer_id, full_name, email, phone, card_number "
            "FROM customers ORDER BY customer_id LIMIT 8"
        ).fetchall()
        stats = conn.execute(
            "SELECT count(*), count(*) FILTER (WHERE created_at > now() - interval '1 minute') FROM orders"
        ).fetchone()
    finally:
        conn.execute("RESET ROLE")

    return {
        "target": "branch" if demo.is_branch(host) else "production",
        "host": host,
        "viewer": viewer,
        "schema": {"total_column": total_col, "has_loyalty_points": points != "NULL"},
        "stats": {"orders": stats[0], "last_minute": stats[1]},
        "orders": [dict(zip(("id", "customer", "status", "total", "points", "at"), map(to_json, r))) for r in orders],
        "customers": [dict(zip(("id", "name", "email", "phone", "card"), r)) for r in customers],
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):  # keep the terminal quiet for filming
        pass

    def send(self, code: int, body: bytes, ctype: str, cache: str = "no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            return self.send(200, (HERE / "shop.html").read_bytes(), "text/html; charset=utf-8")
        if url.path == "/api/state":
            q = parse_qs(url.query)
            host = q.get("host", [""])[0].strip() or config.prod_host()
            viewer = q.get("as", ["app_dev"])[0]
            if not allowed_host(host) or viewer not in VIEWERS:
                return self.send(400, b'{"error":"bad host or viewer"}', "application/json")
            try:
                data = snapshot(host, viewer)
            except Exception as e:  # show the real error in the page, it's useful on camera
                msg = str(e).strip().splitlines()[0][:200]
                return self.send(502, json.dumps({"error": msg}).encode(), "application/json")
            return self.send(200, json.dumps(data).encode(), "application/json")
        if url.path.startswith("/photos/"):
            return self.photo(url.path.removeprefix("/photos/"))
        self.send(404, b"not found", "text/plain")

    def photo(self, slug: str):
        """Serve a real bake photo from photos/ if one exists. Only known names, no paths."""
        if slug not in BAKES:
            return self.send(404, b"not found", "text/plain")
        for ext, ctype in PHOTO_TYPES.items():
            f = HERE / "photos" / f"{slug}.{ext}"
            if f.is_file():
                return self.send(200, f.read_bytes(), ctype, cache="max-age=3600")
        self.send(404, b"no photo yet", "text/plain")  # the page falls back to a drawing


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8088)
    args = p.parse_args()
    server = ThreadingHTTPServer((BIND, args.port), Handler)
    print(f"Shop running at http://{BIND}:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
