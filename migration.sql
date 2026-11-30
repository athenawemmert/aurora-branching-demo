-- Loyalty points migration for Part 2. Run it on a BRANCH as app_dev.
-- demo.py refuses to run it against anything that isn't a branch endpoint.
--
-- The risky line is #1. Changing order_total from numeric to bigint rewrites
-- every row of orders and holds a lock that blocks writes until it finishes.
-- (Checked: widening numeric(10,2) to numeric(12,2) does NOT rewrite, so that
-- wouldn't be a fair example.) The rename also breaks any app code that still
-- writes order_total.

-- 1. Store money as whole cents so points math has no rounding (full table rewrite)
ALTER TABLE orders ALTER COLUMN order_total TYPE BIGINT USING round(order_total * 100)::bigint;
ALTER TABLE orders RENAME COLUMN order_total TO order_total_cents;

-- 2. One loyalty point per whole dollar
ALTER TABLE orders ADD COLUMN loyalty_points INT NOT NULL DEFAULT 0;
UPDATE orders SET loyalty_points = order_total_cents / 100;

-- 3. Index for the "recent orders" page
CREATE INDEX IF NOT EXISTS orders_created_at_idx ON orders (created_at);
