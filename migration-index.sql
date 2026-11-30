-- Agent C: just the index for the "recent orders" page. Run it on a BRANCH as app_dev.
-- No schema changes to columns, so the order bot keeps working.
CREATE INDEX IF NOT EXISTS orders_created_at_idx ON orders (created_at);
