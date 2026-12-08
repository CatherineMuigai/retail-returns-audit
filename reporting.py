"""Write the audit brief, review queue, allocation trail and exception chart."""

import csv
from decimal import Decimal
from html import escape

from audit import PERIOD, credit_totals, totals
from config import SCALE


def gbp(ticks):
    return f"£{Decimal(ticks) / SCALE:,.2f}"


def pounds(ticks):
    return f"{Decimal(ticks) / SCALE:.4f}"


def ratio(numerator, denominator):
    return f"{numerator / denominator:.1%}" if denominator else "n.a."


def table(headers, rows):
    def line(items):
        return "| " + " | ".join(str(item).replace("|", r"\|") for item in items) + " |"

    return "\n".join((line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)))


def write_csv(target, headings, rows):
    with target.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(headings)
        writer.writerows(rows)


def exception_chart(rows, unresolved):
    largest = max((row["value"] for row in rows), default=1)
    height = 158 + 64 * len(rows)
    bars = []
    for index, row in enumerate(rows):
        y = 112 + index * 64
        value = row["value"]
        bar_width = 380 * value / largest
        bars.extend([
            f'<text x="32" y="{y}" class="label">{escape(row["reason"])}</text>',
            f'<text x="688" y="{y}" class="number" text-anchor="end">'
            f'{escape(gbp(value))} · {row["lines"]:,} lines</text>',
            f'<rect x="32" y="{y + 11}" width="380" height="13" rx="3" fill="#DEF0EF"/>',
            f'<rect x="32" y="{y + 11}" width="{bar_width:.2f}" height="13" rx="3" fill="#147D78"/>',
        ])
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="{height}" '
        f'viewBox="0 0 720 {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Unresolved cancellation credits by reason</title>',
        '<desc id="desc">November 2011. Bars show unmatched value in pounds by review reason.</desc>',
        '<style>text{font-family:Arial,sans-serif;fill:#183334}'
        '.title{font-weight:700;font-size:27px}.note{font-size:14px}'
        '.label,.number{font-size:15px}.number{font-weight:700}</style>',
        f'<rect width="720" height="{height}" rx="14" fill="#F5FAFA"/>',
        '<text x="32" y="44" class="title">Unresolved cancellation credits</text>',
        f'<text x="32" y="69" class="note">November 2011 · {escape(gbp(unresolved))} to review</text>',
        *bars,
        f'<line x1="32" x2="688" y1="{height - 49}" y2="{height - 49}" stroke="#C1DCDA"/>',
        f'<text x="32" y="{height - 25}" class="note">UCI Online Retail · October history included</text>',
        '</svg>',
        '',
    ])


def write_outputs(database, folder, checks, short_history):
    folder.mkdir(parents=True, exist_ok=True)
    month = totals(database)
    credits = credit_totals(database)
    reasons = database.execute(
        """
        SELECT reason, COUNT(*) AS lines, SUM(remaining_value) AS value
        FROM review_values
        WHERE remaining_units > 0 AND entry_at >= :start AND entry_at < :end
        GROUP BY reason
        ORDER BY value DESC, reason
        """,
        PERIOD,
    ).fetchall()
    codes = database.execute(
        """
        SELECT stock_code, COUNT(*) AS lines, SUM(remaining_value) AS value
        FROM review_values
        WHERE remaining_units > 0 AND entry_at >= :start AND entry_at < :end
        GROUP BY stock_code
        ORDER BY value DESC, stock_code
        LIMIT 5
        """,
        PERIOD,
    ).fetchall()
    other = database.execute(
        """
        SELECT exception_reason, COUNT(*) AS lines, SUM(signed_value) AS value
        FROM classified
        WHERE class = 'Exception' AND entry_at >= :start AND entry_at < :end
        GROUP BY exception_reason
        ORDER BY lines DESC, exception_reason
        """,
        PERIOD,
    ).fetchall()
    exceptions = database.execute(
        """
        SELECT * FROM review_values
        WHERE remaining_units > 0 AND entry_at >= :start AND entry_at < :end
        ORDER BY remaining_value DESC, line_id
        """,
        PERIOD,
    )
    write_csv(
        folder / "credit-exceptions.csv",
        ("credit_line", "invoice_key", "recorded_at", "stock_code", "country", "credit_units",
         "matched_units", "remaining_units", "unit_price_gbp", "remaining_gbp", "reason"),
        (
            (r["line_id"], r["invoice_key"], r["entry_at"], r["stock_code"], r["country"],
             r["credit_units"], r["matched_units"], r["remaining_units"], pounds(r["unit_price_1e4"]),
             pounds(r["remaining_value"]), r["reason"])
            for r in exceptions
        ),
    )
    allocations = database.execute(
        """
        SELECT a.credit_line, a.sale_line, a.units, c.unit_price_1e4
        FROM allocations AS a
        JOIN ledger AS c ON c.line_id = a.credit_line
        JOIN ledger AS s ON s.line_id = a.sale_line
        WHERE c.entry_at >= :start AND c.entry_at < :end
        ORDER BY a.credit_line, s.entry_at DESC, s.line_id DESC
        """,
        PERIOD,
    )
    write_csv(
        folder / "credit-allocations.csv",
        ("credit_line", "candidate_sale_line", "units", "allocated_gbp"),
        ((r["credit_line"], r["sale_line"], r["units"], pounds(r["units"] * r["unit_price_1e4"]))
         for r in allocations),
    )
    (folder / "credit-exceptions.svg").write_text(
        exception_chart(reasons, credits["unresolved"]), encoding="utf-8", newline="\n"
    )
    delta = short_history["unresolved"] - credits["unresolved"]
    report = [
        "# November retail cancellation audit",
        "",
        "Complete November 2011 reporting month · October 2011 included in match history",
        "",
        f"**{gbp(credits['unresolved'])} unresolved across {credits['unresolved_lines']:,} credit lines.** "
        "Start with the largest unresolved entries by stock code. Confirm how fee and adjustment codes "
        "are posted with finance before treating them as merchandise returns.",
        "",
        "## Signed ledger bridge",
        "",
        table(("Line class", "Count", "Signed value"), [
            ("Positive invoice lines", f"{month['sale_lines']:,}", gbp(month["sales"])),
            ("Cancellation credits", f"{month['credit_lines']:,}", gbp(-month["credits"])),
            ("Other ledger exceptions", f"{month['exception_lines']:,}", gbp(month["other"])),
            ("Source net line value", f"{month['lines']:,}", gbp(month["source_net"])),
        ]),
        "",
        "These are signed invoice-line values in sterling. The ledger includes non-merchandise codes. "
        "Cash collected, refunds paid and goods physically returned require other records.",
        "",
        table(
            ("Other ledger exception", "Lines", "Signed value"),
            [(r["exception_reason"], f"{r['lines']:,}", gbp(r["value"])) for r in other],
        ),
        "",
        "## Cancellation credit review",
        "",
        f"The rule allocated **{gbp(credits['matched'])}** of **{gbp(month['credits'])}** in "
        f"cancellation credits to eligible earlier invoice lines. "
        f"**{ratio(credits['unresolved'], month['credits'])}** of the recorded credit value stayed unresolved. "
        f"{credits['partial_lines']:,} credit lines were partly allocated. Each allocation is an audit candidate.",
        "",
        "![Unresolved cancellation credit value and line counts](credit-exceptions.svg)",
        "",
        table(
            ("Unresolved reason", "Credit lines", "Unresolved value"),
            [(r["reason"], f"{r['lines']:,}", gbp(r["value"])) for r in reasons],
        ),
        "",
        table(
            ("Highest-value unresolved stock codes", "Credit lines", "Unresolved value", "Share of unresolved value"),
            [(r["stock_code"], f"{r['lines']:,}", gbp(r["value"]), ratio(r["value"], credits["unresolved"]))
             for r in codes],
        ),
        "",
        "With only November history, the same rules leave "
        f"**{gbp(short_history['unresolved'])}** unresolved. Including October lowers that by **{gbp(delta)}**. "
        "Earlier invoices outside the supplied slice and different prices can leave valid credits unlinked.",
        "",
        "## Controls",
        "",
        table(("Control", "Difference or violation count"), [(name, value) for name, value in checks.items()]),
        "",
        "Open the [ranked review queue](credit-exceptions.csv) or the [candidate allocation trail](credit-allocations.csv) to trace a line.",
        "",
        "Source: Daqing Chen, *Online Retail* (2015), UCI Machine Learning Repository, [DOI 10.24432/C5BW33](https://doi.org/10.24432/C5BW33), "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).",
        "",
    ]
    (folder / "audit.md").write_text("\n".join(report), encoding="utf-8", newline="\n")
