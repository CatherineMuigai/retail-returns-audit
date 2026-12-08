"""Reconcile a compact retail ledger and review cancellation credits."""

import argparse
import csv
import gzip
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from config import DATA_PATH, HISTORY_START, REPORT_END, REPORT_START, ROOT

PERIOD = {"start": REPORT_START, "end": REPORT_END}
FIELDS = (
    "line_id", "invoice_key", "entry_type", "entry_at", "buyer_key",
    "stock_code", "country", "quantity", "unit_price_1e4",
)


@dataclass
class SaleLot:
    line_id: int
    units_left: int


def import_ledger(database, data_path):
    database.row_factory = sqlite3.Row
    database.executescript((ROOT / "ledger.sql").read_text(encoding="utf-8"))
    with gzip.open(data_path, "rt", encoding="utf-8", newline="") as file, database:
        rows = csv.reader(file)
        if tuple(next(rows, ())) != FIELDS:
            raise ValueError("Unexpected ledger header.")
        database.executemany("INSERT INTO ledger VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)


def group_key(row):
    return tuple(row[field] for field in ("buyer_key", "stock_code", "country", "unit_price_1e4"))


def allocate_credits(database, history_start):
    # Process credits before sales at an identical timestamp. A possible
    # earlier event at the same recorded instant cannot prove eligibility.
    ordered = """
        SELECT * FROM classified
        WHERE entry_at >= ? AND entry_at < ? AND class IN ('Sale', 'Credit')
        ORDER BY entry_at, CASE class WHEN 'Credit' THEN 0 ELSE 1 END, line_id
    """
    buckets = {}
    postings = []
    review = []
    with database:
        database.execute("DELETE FROM allocations")
        database.execute("DELETE FROM credit_review")
        for row in database.execute(ordered, (history_start, REPORT_END)):
            key = group_key(row)
            if row["class"] == "Sale":
                if row["buyer_key"]:
                    buckets.setdefault(key, []).append(SaleLot(row["line_id"], row["quantity"]))
                continue

            requested = -row["quantity"]
            remaining = requested
            bucket = buckets.get(key)
            if not row["buyer_key"]:
                reason = "Missing buyer reference"
            elif bucket is None:
                reason = "No eligible earlier sale in slice"
            else:
                while remaining and bucket:
                    lot = bucket[-1]
                    units = min(lot.units_left, remaining)
                    postings.append((row["line_id"], lot.line_id, units))
                    lot.units_left -= units
                    remaining -= units
                    if lot.units_left == 0:
                        bucket.pop()
                reason = "Insufficient earlier units" if remaining else "Fully allocated"
            review.append((row["line_id"], requested - remaining, remaining, reason))
        database.executemany("INSERT INTO allocations VALUES (?, ?, ?)", postings)
        database.executemany("INSERT INTO credit_review VALUES (?, ?, ?, ?)", review)


def totals(database):
    return database.execute(
        """
        SELECT COUNT(*) AS lines, COUNT(DISTINCT invoice_key) AS invoices,
               COALESCE(SUM(signed_value), 0) AS source_net,
               COALESCE(SUM(CASE WHEN class = 'Sale' THEN signed_value END), 0) AS sales,
               COALESCE(-SUM(CASE WHEN class = 'Credit' THEN signed_value END), 0) AS credits,
               COALESCE(SUM(CASE WHEN class = 'Exception' THEN signed_value END), 0) AS other,
               COUNT(CASE WHEN class = 'Exception' THEN 1 END) AS exception_lines,
               COUNT(CASE WHEN class = 'Sale' THEN 1 END) AS sale_lines,
               COUNT(CASE WHEN class = 'Credit' THEN 1 END) AS credit_lines
        FROM classified
        WHERE entry_at >= :start AND entry_at < :end
        """,
        PERIOD,
    ).fetchone()


def credit_totals(database):
    return database.execute(
        """
        SELECT COUNT(*) AS reviewed,
               COUNT(CASE WHEN remaining_units > 0 THEN 1 END) AS unresolved_lines,
               COUNT(CASE WHEN remaining_units > 0 AND matched_units > 0 THEN 1 END) AS partial_lines,
               COALESCE(SUM(matched_value), 0) AS matched,
               COALESCE(SUM(remaining_value), 0) AS unresolved
        FROM review_values
        WHERE entry_at >= :start AND entry_at < :end
        """,
        PERIOD,
    ).fetchone()


def controls(database, history_start):
    month = totals(database)
    credit = credit_totals(database)
    checks = {
        "Source signed value minus classified bridge": (
            month["source_net"] - (month["sales"] - month["credits"] + month["other"])
        ),
        "Credit value minus matched and unresolved value": (
            month["credits"] - credit["matched"] - credit["unresolved"]
        ),
        "Month credit lines minus reviewed lines": month["credit_lines"] - credit["reviewed"],
    }
    checks["Sale lots allocated above source quantity"] = database.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT a.sale_line
            FROM allocations AS a
            JOIN ledger AS l ON l.line_id = a.sale_line
            GROUP BY a.sale_line
            HAVING SUM(a.units) > l.quantity
        )
        """
    ).fetchone()[0]
    checks["Allocation rows violating identity, price or strict time order"] = database.execute(
        """
        SELECT COUNT(*)
        FROM allocations AS a
        JOIN classified AS s ON s.line_id = a.sale_line
        JOIN classified AS c ON c.line_id = a.credit_line
        WHERE s.entry_at >= c.entry_at OR s.entry_at < ?
           OR s.class <> 'Sale' OR c.class <> 'Credit'
           OR s.buyer_key = '' OR s.buyer_key <> c.buyer_key
           OR s.stock_code <> c.stock_code OR s.country <> c.country
           OR s.unit_price_1e4 <> c.unit_price_1e4
        """,
        (history_start,),
    ).fetchone()[0]
    checks["Credit rows failing unit conservation or allocation tie-out"] = database.execute(
        """
        WITH posted AS (
            SELECT credit_line, SUM(units) AS units FROM allocations GROUP BY credit_line
        )
        SELECT COUNT(*)
        FROM classified AS c
        LEFT JOIN credit_review AS r ON r.credit_line = c.line_id
        LEFT JOIN posted AS p ON p.credit_line = c.line_id
        WHERE c.class = 'Credit' AND c.entry_at >= ? AND c.entry_at < ? AND
              (r.credit_line IS NULL OR r.matched_units + r.remaining_units <> -c.quantity
               OR r.matched_units <> COALESCE(p.units, 0))
        """,
        (history_start, REPORT_END),
    ).fetchone()[0]
    return checks


def main():
    from reporting import write_outputs

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA_PATH)
    parser.add_argument("--output", type=Path, default=ROOT / "reports")
    args = parser.parse_args()
    with closing(sqlite3.connect(":memory:")) as database:
        import_ledger(database, args.data)
        # The shorter lookback is a sensitivity comparison, not the main result.
        allocate_credits(database, REPORT_START)
        short_history = credit_totals(database)
        allocate_credits(database, HISTORY_START)
        checks = controls(database, HISTORY_START)
        if any(checks.values()):
            raise SystemExit(f"Audit controls failed: {checks}")
        write_outputs(database, args.output, checks, short_history)
    print(f"Audit checks passed. Reports in {args.output}")


if __name__ == "__main__":
    main()
