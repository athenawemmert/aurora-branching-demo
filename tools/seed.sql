-- Fake "shop" data for the Aurora database branches demo.
-- EVERYTHING here is fake and safe to show on camera:
--   emails use example.com (reserved for tests)
--   phones use 555-01xx (reserved for fiction)
--   cards use the 4111 test card prefix
-- Safe to re-run: it drops and rebuilds the tables.

DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id  BIGINT PRIMARY KEY,
    full_name    TEXT NOT NULL,
    email        TEXT NOT NULL,
    phone        TEXT NOT NULL,
    address      TEXT NOT NULL,
    birth_date   DATE NOT NULL,
    card_number  TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- orders and order_items carry customer_id so Constellation can keep
-- them on the same shard as their customer (collocation).
CREATE TABLE orders (
    order_id     BIGINT NOT NULL,
    customer_id  BIGINT NOT NULL,
    status       TEXT NOT NULL,
    order_total  NUMERIC(10,2) NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (customer_id, order_id)
);

CREATE TABLE order_items (
    order_id     BIGINT NOT NULL,
    customer_id  BIGINT NOT NULL,
    line_no      INT NOT NULL,
    product      TEXT NOT NULL,
    quantity     INT NOT NULL,
    unit_price   NUMERIC(10,2) NOT NULL,
    PRIMARY KEY (customer_id, order_id, line_no)
);

-- 10,000 fake customers
WITH
first_names AS (SELECT ARRAY['Maria','James','Aisha','Wei','Sofia','Diego','Priya','Liam','Fatima','Noah',
                             'Yuki','Olivia','Kwame','Emma','Mateo','Zara','Lucas','Amara','Ethan','Lena'] AS a),
last_names  AS (SELECT ARRAY['Lopez','Smith','Khan','Chen','Rossi','Garcia','Patel','Murphy','Ali','Johnson',
                             'Tanaka','Brown','Mensah','Wilson','Silva','Ahmed','Martin','Okafor','Lee','Novak'] AS a),
streets     AS (SELECT ARRAY['Maple St','Oak Ave','Pine Rd','Cedar Ln','Elm Dr','Birch Way','Willow Ct','Aspen Pl'] AS a),
cities      AS (SELECT ARRAY['Springfield','Riverton','Lakeview','Fairview','Greenville','Hillcrest'] AS a)
INSERT INTO customers (customer_id, full_name, email, phone, address, birth_date, card_number)
SELECT
    g,
    f.a[1 + (g % 20)] || ' ' || l.a[1 + ((g * 7) % 20)],
    lower(f.a[1 + (g % 20)] || '.' || l.a[1 + ((g * 7) % 20)]) || g || '@example.com',
    '(555) 01' || (g % 10)::text || '-' || lpad(((g * 37) % 10000)::text, 4, '0'),
    (1 + g % 999) || ' ' || s.a[1 + (g % 8)] || ', ' || c.a[1 + (g % 6)],
    DATE '1960-01-01' + ((g * 37) % 16000),
    '4111 1111 1111 ' || lpad((g % 10000)::text, 4, '0')
FROM generate_series(1, 10000) AS g, first_names f, last_names l, streets s, cities c;

-- 100,000 orders (10 per customer)
INSERT INTO orders (order_id, customer_id, status, order_total, created_at)
SELECT
    o,
    1 + (o % 10000),
    (ARRAY['placed','shipped','delivered','returned'])[1 + (o % 4)],
    round((5 + (o * 7919 % 50000) / 100.0)::numeric, 2),
    now() - ((o % 365) || ' days')::interval
FROM generate_series(1, 100000) AS o;

-- 1 to 3 items per order
INSERT INTO order_items (order_id, customer_id, line_no, product, quantity, unit_price)
SELECT
    o.order_id,
    o.customer_id,
    n,
    (ARRAY['Banana bread','Pumpkin bread','Chocolate chip cookies','Snickerdoodles','Blueberry muffins','Brookies','Churros','Mexican wedding cakes'])[1 + ((o.order_id + n) % 8)],
    1 + ((o.order_id + n) % 3),
    round((3 + ((o.order_id * n * 31) % 9000) / 100.0)::numeric, 2)
FROM orders o
CROSS JOIN LATERAL generate_series(1, 1 + (o.order_id % 3)::int) AS n;

ANALYZE customers;
ANALYZE orders;
ANALYZE order_items;
