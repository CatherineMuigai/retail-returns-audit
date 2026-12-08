"""Rebuild the de-identified ledger slice from UCI's original archive."""

import argparse
import csv
import gzip
import io
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from config import DATA_PATH, HISTORY_START, REPORT_END, SCALE


def extract(archive, output):
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise SystemExit("Extraction requires openpyxl. The supplied data slice runs without it.") from error

    with ZipFile(archive) as source:
        workbook = load_workbook(
            io.BytesIO(source.read("Online Retail.xlsx")), read_only=True, data_only=True
        )
    invoice_keys = {}
    buyer_keys = {}
    counts = Counter()
    first_day = date.fromisoformat(HISTORY_START)
    last_day = date.fromisoformat(REPORT_END)
    try:
        rows = workbook.active.values
        expected = (
            "InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate",
            "UnitPrice", "CustomerID", "Country",
        )
        if tuple(next(rows)) != expected:
            raise ValueError("Unexpected source header.")
        with output.open("wb") as file:
            with gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as compressed:
                with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text:
                    writer = csv.writer(text, lineterminator="\n")
                    writer.writerow((
                        "line_id", "invoice_key", "entry_type", "entry_at", "buyer_key",
                        "stock_code", "country", "quantity", "unit_price_1e4",
                    ))
                    for invoice, code, _, qty, timestamp, price, buyer, country in rows:
                        if not isinstance(timestamp, datetime):
                            raise ValueError("Unexpected invoice date type in source.")
                        if not first_day <= timestamp.date() < last_day:
                            continue
                        if invoice is None or code is None or country is None:
                            raise ValueError("Missing invoice, stock code or country.")
                        unit_value = Decimal(str(price)) * SCALE
                        unit_ticks = round(unit_value)
                        if abs(unit_value - unit_ticks) > Decimal("0.00001"):
                            raise ValueError("Price precision exceeds the ledger scale.")
                        if int(qty) != qty:
                            raise ValueError("Non-integer quantity in source.")
                        invoice = str(invoice).strip().upper()
                        if invoice.startswith("C"):
                            entry_type = "Cancellation"
                        elif invoice.isdecimal():
                            entry_type = "Invoice"
                        else:
                            entry_type = "Adjustment"
                        invoice_key = invoice_keys.setdefault(invoice, f"I{len(invoice_keys) + 1:06d}")
                        buyer_key = ""
                        if buyer is not None:
                            buyer_key = buyer_keys.setdefault(buyer, f"B{len(buyer_keys) + 1:05d}")
                        counts["lines"] += 1
                        counts[entry_type] += 1
                        writer.writerow((
                            counts["lines"], invoice_key, entry_type, timestamp.isoformat(timespec="seconds"),
                            buyer_key, str(code).strip().upper(), str(country).strip(), int(qty), unit_ticks,
                        ))
    finally:
        workbook.close()
    print(dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="UCI online+retail.zip")
    parser.add_argument("--output", type=Path, default=DATA_PATH)
    args = parser.parse_args()
    extract(args.archive, args.output)
