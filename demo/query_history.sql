-- Hello Shop: queries an analyst ran against the database.
-- SQLite keeps no query log, so build_ontology.py feeds these to Auto Ontology
-- as the connector's query history (what pg_stat_activity or Snowflake's
-- QUERY_HISTORY would provide). Auto Ontology mines them for SQL attributes.
-- One statement per query, separated by semicolons.

SELECT sum(ol.quantity * ol.unit_price) AS revenue
FROM order_lines ol JOIN orders o ON o.order_id = ol.order_id
WHERE o.status = 'shipped';

SELECT c.country, sum(ol.quantity * ol.unit_price) AS revenue
FROM order_lines ol
JOIN orders o ON o.order_id = ol.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'shipped'
GROUP BY c.country ORDER BY revenue DESC;

SELECT p.name, sum(ol.quantity) AS units_sold
FROM order_lines ol
JOIN orders o ON o.order_id = ol.order_id
JOIN products p ON p.product_id = ol.product_id
WHERE o.status = 'shipped'
GROUP BY p.name ORDER BY units_sold DESC;

SELECT p.category, sum(ol.quantity * ol.unit_price) AS revenue
FROM order_lines ol
JOIN products p ON p.product_id = ol.product_id
JOIN orders o ON o.order_id = ol.order_id
WHERE o.status = 'shipped'
GROUP BY p.category;

SELECT o.order_id, sum(ol.quantity * ol.unit_price) AS order_total
FROM orders o JOIN order_lines ol ON ol.order_id = o.order_id
GROUP BY o.order_id;

SELECT avg(order_total) AS average_order_value FROM (
  SELECT o.order_id, sum(ol.quantity * ol.unit_price) AS order_total
  FROM orders o JOIN order_lines ol ON ol.order_id = o.order_id
  WHERE o.status = 'shipped'
  GROUP BY o.order_id
);

SELECT status, count(order_id) AS orders FROM orders GROUP BY status;

SELECT count(DISTINCT customer_id) AS active_customers
FROM orders WHERE status = 'shipped';

SELECT strftime('%Y-%m', order_date) AS month, count(order_id) AS orders
FROM orders GROUP BY month ORDER BY month;

SELECT c.full_name, count(o.order_id) AS orders
FROM customers c JOIN orders o ON o.customer_id = c.customer_id
GROUP BY c.full_name ORDER BY orders DESC;
