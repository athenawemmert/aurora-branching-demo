-- Agent B: the safer loyalty points migration. Run it on a BRANCH as app_dev.
-- Same goal as migration.sql, but it keeps order_total as it is, so the
-- order bot (and any app code that writes order_total) keeps working.
-- No column type change, so no full table rewrite.

-- 1. One loyalty point per whole dollar (new column; the existing data isn't rewritten)
ALTER TABLE orders ADD COLUMN loyalty_points INT NOT NULL DEFAULT 0;
UPDATE orders SET loyalty_points = floor(order_total)::int;

-- 2. Index for the "recent orders" page
CREATE INDEX IF NOT EXISTS orders_created_at_idx ON orders (created_at);
