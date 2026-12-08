import sqlite3
import unittest
from pathlib import Path

import audit
from config import DATA_PATH, HISTORY_START, REPORT_START


def entry(line, date, quantity, price=10_000, buyer="B00001", kind="Invoice", code="X", country="UK"):
    return (line, f"I{line:06d}", kind, date, buyer, code, country, quantity, price)


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(Path(audit.__file__).with_name("ledger.sql").read_text(encoding="utf-8"))

    def load(self, *rows, history_start=HISTORY_START):
        self.db.executemany("INSERT INTO ledger VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        audit.allocate_credits(self.db, history_start)

    def allocations(self):
        return [
            tuple(row) for row in self.db.execute("SELECT * FROM allocations ORDER BY credit_line, sale_line")
        ]

    def test_recent_lots_first_then_partial_balance(self):
        self.load(
            entry(1, "2011-11-01T09:00:00", 3),
            entry(2, "2011-11-01T10:00:00", 2),
            entry(3, "2011-11-01T11:00:00", -4, kind="Cancellation"),
            entry(4, "2011-11-01T12:00:00", -2, kind="Cancellation"),
        )
        self.assertEqual(self.allocations(), [(3, 1, 2), (3, 2, 2), (4, 1, 1)])
        credit = self.db.execute("SELECT * FROM credit_review WHERE credit_line = 4").fetchone()
        self.assertEqual((credit["matched_units"], credit["remaining_units"]), (1, 1))
        self.assertEqual(credit["reason"], "Insufficient earlier units")
        self.assertTrue(all(value == 0 for value in audit.controls(self.db, HISTORY_START).values()))

    def test_excludes_same_time_wrong_buyer_country_and_price(self):
        self.load(
            entry(1, "2011-11-01T09:00:00", 10, buyer="B00002"),
            entry(2, "2011-11-01T09:00:00", 10, price=10_100),
            entry(3, "2011-11-01T09:00:00", 10, country="France"),
            entry(4, "2011-11-01T10:00:00", 10),
            entry(5, "2011-11-01T10:00:00", -3, kind="Cancellation"),
            entry(6, "2011-11-01T11:00:00", -3, buyer="", kind="Cancellation"),
        )
        self.assertFalse(self.allocations())
        reasons = self.db.execute("SELECT reason FROM credit_review ORDER BY credit_line")
        self.assertEqual([r["reason"] for r in reasons],
                         ["No eligible earlier sale in slice", "Missing buyer reference"])

    def test_uses_history_without_reusing_history_units(self):
        self.load(
            entry(1, "2011-10-01T09:00:00", 5),
            entry(2, "2011-10-10T09:00:00", -4, kind="Cancellation"),
            entry(3, "2011-11-01T10:00:00", -3, kind="Cancellation"),
        )
        self.assertEqual(self.allocations(), [(2, 1, 4), (3, 1, 1)])
        self.assertEqual(audit.credit_totals(self.db)["unresolved"], 20_000)
        audit.allocate_credits(self.db, REPORT_START)
        self.assertEqual(audit.credit_totals(self.db)["unresolved"], 30_000)

    def test_classification_preserves_nonstandard_signed_entries(self):
        self.load(
            entry(1, "2011-11-01T09:00:00", 5),
            entry(2, "2011-11-01T10:00:00", -3, kind="Cancellation"),
            entry(3, "2011-11-01T11:00:00", -1, price=5_000),
            entry(4, "2011-11-01T12:00:00", 2, price=0),
            entry(5, "2011-11-01T13:00:00", 2, price=-1_000, kind="Adjustment"),
        )
        month = audit.totals(self.db)
        self.assertEqual((month["sales"], month["credits"], month["other"], month["source_net"]),
                         (50_000, 30_000, -7_000, 13_000))
        self.assertEqual(month["exception_lines"], 3)

    def test_december_credit_stays_outside_the_month(self):
        self.load(
            entry(1, "2011-11-30T17:55:00", 5),
            entry(2, "2011-12-01T00:00:00", -2, kind="Cancellation"),
        )
        self.assertEqual(audit.totals(self.db)["lines"], 1)
        self.assertEqual(audit.credit_totals(self.db)["reviewed"], 0)


class SnapshotTests(unittest.TestCase):
    def test_published_snapshot_reconciles(self):
        database = sqlite3.connect(":memory:")
        self.addCleanup(database.close)
        audit.import_ledger(database, DATA_PATH)
        self.assertEqual(database.execute("SELECT COUNT(*) FROM ledger").fetchone()[0], 145_453)
        audit.allocate_credits(database, HISTORY_START)
        month = audit.totals(database)
        self.assertEqual((month["lines"], month["source_net"]), (84_711, 14_617_562_500))
        credit = audit.credit_totals(database)
        self.assertEqual((credit["reviewed"], credit["unresolved_lines"], credit["unresolved"]),
                         (1_076, 315, 266_708_800))
        self.assertTrue(all(value == 0 for value in audit.controls(database, HISTORY_START).values()))
