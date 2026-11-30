# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "psycopg[binary]==3.2.3",
#     "boto3==1.35.99",
# ]
# ///
"""Demo helper for the Aurora database branches video.

Every connection signs in with a short-lived IAM token (the cluster is IAM-only),
so there are no passwords anywhere.

Usage (run from this folder):
  uv run demo.py ping                       # check you can connect
  uv run demo.py seed                       # rebuild the fake shop on production
  uv run demo.py mask                       # masking policy + app_dev user on production
  uv run demo.py peek [--user app_dev]      # first 5 customers
  uv run demo.py compare                    # same query as postgres and as app_dev
  uv run demo.py counts                     # row counts
  uv run demo.py schema [--host BRANCH]     # orders columns and indexes
  uv run demo.py migrate --host BRANCH --user app_dev   # loyalty points (branches only)
  uv run demo.py bot [--host HOST]          # place orders until Ctrl+C

Defaults: your cluster (DEMO_CLUSTER, default branching-demo) in AWS_REGION, user postgres.
Override with --host/--user or DEMO_HOST/DEMO_USER. See tools/config.py.
"""

import argparse
import os
import random
import sys
import time
from pathlib import Path

import boto3
import psycopg

import config

HERE = Path(__file__).parent
DEFAULTS = {
    "host": os.environ.get("DEMO_HOST", ""),  # empty = look up your cluster's endpoint
    "port": int(os.environ.get("DEMO_PORT", "5432")),
    "user": os.environ.get("DEMO_USER", "postgres"),
    "dbname": os.environ.get("DEMO_DB", "postgres"),
    "region": config.REGION,
}
CUSTOMER_COLUMNS = "customer_id, full_name, email, phone, card_number"


def is_branch(host: str) -> bool:
    # Branch endpoints look like <random>.branch.<region>.rds.amazonaws.com
    return ".branch." in host


def connect(args) -> psycopg.Connection:
    """TLS connection using an IAM auth token (tokens last 15 minutes)."""
    token = boto3.client("rds", region_name=args.region).generate_db_auth_token(
        DBHostname=args.host, Port=args.port, DBUsername=args.user, Region=args.region
    )
    return psycopg.connect(
        host=args.host, port=args.port, user=args.user, dbname=args.dbname,
        password=token, sslmode="require", connect_timeout=15, autocommit=True,
    )


def print_customers(rows):
    print(f"{'id':>4}  {'name':16} {'email':30} {'phone':16} card")
    for r in rows:
        print(f"{r[0]:>4}  {r[1]:16} {r[2]:30} {r[3]:16} {r[4]}")


def run_sql_file(args, name: str):
    # The SQL you show on camera sits in the demo folder; seed.sql sits here in tools/.
    path = next(p for p in (HERE.parent / name, HERE / name) if p.exists())
    sql = path.read_text()
    with connect(args) as conn:
        start = time.time()
        conn.execute(sql)
        print(f"Ran {name} in {time.time() - start:.1f}s")


def cmd_ping(args):
    with connect(args) as conn:
        user, version = conn.execute("SELECT current_user, version()").fetchone()
    print(f"Connected as {user}\n{version}")


def cmd_seed(args):
    if is_branch(args.host):
        sys.exit("seed rebuilds production. Run it without --host.")
    run_sql_file(args, "seed.sql")
    cmd_counts(args)


def cmd_mask(args):
    if is_branch(args.host):
        sys.exit("mask sets the rules on production. Branches copy them. Run it without --host.")
    run_sql_file(args, "masking.sql")
    cmd_compare(args)


def cmd_peek(args):
    with connect(args) as conn:
        rows = conn.execute(
            f"SELECT {CUSTOMER_COLUMNS} FROM customers ORDER BY customer_id LIMIT 5"
        ).fetchall()
    print(f"== customers as {args.user}")
    print_customers(rows)


def cmd_compare(args):
    """Same query twice: as postgres (real values), then as app_dev (masked)."""
    query = f"SELECT {CUSTOMER_COLUMNS} FROM customers ORDER BY customer_id LIMIT 3"
    with connect(args) as conn:
        print("== as postgres")
        print_customers(conn.execute(query).fetchall())
        conn.execute("SET ROLE app_dev")
        print("\n== as app_dev")
        print_customers(conn.execute(query).fetchall())
        print("\n== app_dev searches for a phone number")
        try:
            conn.execute("SELECT count(*) FROM customers WHERE phone = '(555) 011-0037'").fetchone()
            print("allowed (masking is NOT working)")
        except psycopg.Error as e:
            print(f"blocked: {str(e).strip().splitlines()[0]}")
        conn.execute("RESET ROLE")


def cmd_counts(args):
    with connect(args) as conn:
        for table in ("customers", "orders", "order_items"):
            n = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            print(f"{table:12} {n:>8,}")


def cmd_schema(args):
    """Columns (with real types) and indexes of orders."""
    with connect(args) as conn:
        cols = conn.execute(
            "SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute "
            "WHERE attrelid = 'orders'::regclass AND attnum > 0 AND NOT attisdropped "
            "ORDER BY attnum"
        ).fetchall()
        idx = conn.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'orders' ORDER BY 1"
        ).fetchall()
    print(f"== orders on {'BRANCH' if is_branch(args.host) else 'PRODUCTION'}")
    for name, dtype in cols:
        print(f"   {name:18} {dtype}")
    print(f"   indexes: {', '.join(i[0] for i in idx)}")


MIGRATIONS = ("migration.sql", "migration-safe.sql", "migration-index.sql")


def cmd_migrate(args):
    if not is_branch(args.host):
        sys.exit("Refusing: migrate only runs on a branch. Pass --host <branch endpoint>.")
    # Only the demo's own migration files, never an arbitrary path.
    if args.file not in MIGRATIONS:
        sys.exit(f"Unknown migration {args.file}. Pick one of: {', '.join(MIGRATIONS)}")
    run_sql_file(args, args.file)
    cmd_schema(args)


def cmd_bot(args):
    """Place an order and read it back, over and over. This is the live traffic."""
    conn = connect(args)
    next_id = conn.execute("SELECT coalesce(max(order_id), 0) + 1 FROM orders").fetchone()[0]
    ok = fail = 0
    print("Order bot running. Ctrl+C to stop.")
    try:
        while True:
            customer = random.randint(1, 10000)
            total = round(random.uniform(5, 500), 2)
            t0 = time.time()
            try:
                conn.execute(
                    "INSERT INTO orders (order_id, customer_id, status, order_total) "
                    "VALUES (%s, %s, 'placed', %s)",
                    (next_id, customer, total),
                )
                conn.execute(
                    "SELECT 1 FROM orders WHERE customer_id = %s AND order_id = %s",
                    (customer, next_id),
                ).fetchone()
                ok += 1
                ms = (time.time() - t0) * 1000
                print(f"order {next_id:>7} customer {customer:>5} ${total:>7.2f}  {ms:4.0f} ms  ok={ok} fail={fail}")
                next_id += 1
            except psycopg.Error as e:
                fail += 1
                print(f"FAILED: {str(e).strip().splitlines()[0][:90]}  ok={ok} fail={fail}")
                conn.close()
                time.sleep(1)
                conn = connect(args)  # fresh token and connection
            time.sleep(args.delay)
    except KeyboardInterrupt:
        print(f"\nStopped. ok={ok} fail={fail}")
    finally:
        conn.close()


COMMANDS = {
    "ping": cmd_ping, "seed": cmd_seed, "mask": cmd_mask, "peek": cmd_peek,
    "compare": cmd_compare, "counts": cmd_counts, "schema": cmd_schema,
    "migrate": cmd_migrate, "bot": cmd_bot,
}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=COMMANDS)
    for key, val in DEFAULTS.items():
        p.add_argument(f"--{key}", type=type(val), default=val)
    p.add_argument("--delay", type=float, default=0.5, help="seconds between bot orders")
    p.add_argument("--file", default="migration.sql", help=f"migrate only: one of {', '.join(MIGRATIONS)}")
    args = p.parse_args()
    args.host = args.host or config.prod_host()
    COMMANDS[args.command](args)


if __name__ == "__main__":
    main()
