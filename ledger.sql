PRAGMA foreign_keys = ON;

CREATE TABLE ledger (
    line_id INTEGER PRIMARY KEY,
    invoice_key TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('Invoice', 'Cancellation', 'Adjustment')),
    entry_at TEXT NOT NULL,
    buyer_key TEXT NOT NULL,
    stock_code TEXT NOT NULL,
    country TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price_1e4 INTEGER NOT NULL
);

CREATE VIEW classified AS
SELECT *,
       quantity * unit_price_1e4 AS signed_value,
       CASE
           WHEN entry_type = 'Invoice' AND quantity > 0 AND unit_price_1e4 > 0 THEN 'Sale'
           WHEN entry_type = 'Cancellation' AND quantity < 0 AND unit_price_1e4 > 0 THEN 'Credit'
           ELSE 'Exception'
       END AS class,
       CASE
           WHEN entry_type = 'Adjustment' THEN 'Other invoice prefix'
           WHEN quantity = 0 THEN 'Zero quantity'
           WHEN unit_price_1e4 = 0 THEN 'Zero unit price'
           WHEN unit_price_1e4 < 0 THEN 'Negative unit price'
           WHEN entry_type = 'Invoice' AND quantity < 0 THEN 'Negative quantity on regular invoice'
           WHEN entry_type = 'Cancellation' AND quantity > 0 THEN 'Positive quantity on cancellation'
       END AS exception_reason
FROM ledger;

CREATE TABLE allocations (
    credit_line INTEGER NOT NULL REFERENCES ledger,
    sale_line INTEGER NOT NULL REFERENCES ledger,
    units INTEGER NOT NULL CHECK (units > 0),
    PRIMARY KEY (credit_line, sale_line)
);

CREATE TABLE credit_review (
    credit_line INTEGER PRIMARY KEY REFERENCES ledger,
    matched_units INTEGER NOT NULL CHECK (matched_units >= 0),
    remaining_units INTEGER NOT NULL CHECK (remaining_units >= 0),
    reason TEXT NOT NULL
);

CREATE VIEW review_values AS
SELECT l.line_id, l.invoice_key, l.entry_at, l.stock_code, l.country, l.unit_price_1e4,
       -l.quantity AS credit_units, -l.signed_value AS credit_value,
       r.matched_units, r.matched_units * l.unit_price_1e4 AS matched_value,
       r.remaining_units, r.remaining_units * l.unit_price_1e4 AS remaining_value, r.reason
FROM credit_review AS r
JOIN classified AS l ON l.line_id = r.credit_line;
