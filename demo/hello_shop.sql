-- Hello Shop: a deliberately tiny sales database for the Auto Ontology demo.
PRAGMA foreign_keys = ON;

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    full_name   TEXT NOT NULL,
    email       TEXT,
    country     TEXT NOT NULL
);

CREATE TABLE products (
    product_id  INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    unit_price  NUMERIC NOT NULL
);

CREATE TABLE orders (
    order_id    INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date  DATE NOT NULL,
    status      TEXT NOT NULL
);

CREATE TABLE order_lines (
    order_line_id INTEGER PRIMARY KEY,
    order_id      INTEGER NOT NULL REFERENCES orders(order_id),
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    quantity      INTEGER NOT NULL,
    unit_price    NUMERIC NOT NULL
);

INSERT INTO customers VALUES
 (1, 'Ada Lovelace',   'ada@example.com',   'United Kingdom'),
 (2, 'Alan Turing',    'alan@example.com',  'United Kingdom'),
 (3, 'Grace Hopper',   'grace@example.com', 'United States'),
 (4, 'Edsger Dijkstra','edsger@example.com','Netherlands'),
 (5, 'Ingrid Daubechies','ingrid@example.com','Belgium');

INSERT INTO products VALUES
 (1, 'Hello World Mug',     'Merchandise', 12.50),
 (2, 'Ontology T-shirt',    'Merchandise', 24.00),
 (3, 'Knowledge Graph Book','Books',       39.90),
 (4, 'SQL Sticker Pack',    'Merchandise',  4.99),
 (5, 'GPU Mouse Pad',       'Accessories', 15.00);

INSERT INTO orders VALUES
 (1, 1, '2026-01-05', 'shipped'),
 (2, 2, '2026-01-12', 'shipped'),
 (3, 3, '2026-02-02', 'shipped'),
 (4, 1, '2026-02-20', 'cancelled'),
 (5, 4, '2026-03-01', 'shipped'),
 (6, 5, '2026-03-15', 'pending'),
 (7, 3, '2026-03-18', 'shipped');

INSERT INTO order_lines VALUES
 (1, 1, 1, 2, 12.50),
 (2, 1, 4, 3,  4.99),
 (3, 2, 3, 1, 39.90),
 (4, 3, 2, 2, 24.00),
 (5, 3, 5, 1, 15.00),
 (6, 4, 1, 1, 12.50),
 (7, 5, 3, 2, 39.90),
 (8, 6, 2, 1, 24.00),
 (9, 7, 1, 4, 12.50),
 (10,7, 4, 2,  4.99);
