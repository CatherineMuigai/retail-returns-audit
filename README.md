# Retail cancellation audit

**Where should a finance reviewer start when a cancellation cannot be tied to an earlier invoice line?** This project covers a UK online retailer’s November 2011 invoice ledger. Python allocates cancellation quantities to eligible earlier invoice lines. SQLite separates the positive invoices, cancellation credits, and other entries and checks that the resulting values and quantities reconcile.

November contains **£1,509,496.33** in positive invoice lines and **£47,740.08** in recorded cancellation credits. The matching rule leaves **£26,670.88** unresolved. Two lines coded **AMAZONFEE** account for **£14,163.40**, or **53.1%** of that balance. Both have blank buyer references. I would ask finance how it expects that code to be linked before spending time on the long tail of smaller entries.

![Breakdown of unresolved cancellation credit value](reports/credit-exceptions.svg)

[Read the audit brief](reports/audit.md) · [Open the credit review queue](reports/credit-exceptions.csv) · [Inspect candidate allocations](reports/credit-allocations.csv)

## Run it offline

Use Python 3.10 or newer. The supplied snapshot, SQLite module, and report generator run with the standard library.

```powershell
python audit.py
python -m unittest -v
```

The command rebuilds all four files in `reports/`. Use `--output another-folder` to keep a separate copy. A failed control stops generation.

## What the line values measure

| Population | Rule | How it enters the bridge |
| --- | --- | --- |
| Positive invoice lines | Standard numeric invoice, positive quantity and positive unit price | Add quantity × unit price |
| Cancellation credits | C-prefixed invoice, negative quantity and positive unit price | Subtract the credit magnitude |
| Other ledger exceptions | Everything outside the first two groups | Carry the original signed value separately |

These are posted line values in pounds sterling. The file includes stock codes for fees and postage alongside merchandise. Its source has no payment settlement or warehouse receipt records. Use a payments ledger to confirm a cash refund and an inventory record to confirm a physical return.

## How a credit gets a candidate allocation

1. Use the same project-local buyer key, stock code, country and unit price. A missing buyer key stays in the review queue. A price change requires separate evidence.
2. Consider sale lines with a recorded time **strictly earlier** than the credit. Process credits with the same timestamp in extract row order. Rank eligible sale lots newest first, breaking equal sale times by descending extract row order. The source timestamps are used as recorded, without a time zone conversion.
3. Allocate as many units as the lot can cover. Continue across earlier lots if needed. Once a credit consumes sale units, those units are unavailable to later credits. A row can therefore be fully allocated, partially allocated, or wholly unresolved.
4. Let October credits consume October lots before reporting November. Re-run with November alone to show sensitivity to the date slice. In this extract, October history reduced unresolved value by **£4,569.99**.

The source provides no link from a cancellation invoice to an original sale. Each allocation is a reproducible candidate, with credit and sale row IDs in the trail. Several eligible purchases can share an exact key. Use original documents when an exact invoice reference matters.

[ledger.sql](ledger.sql) classifies the inputs. [audit.py](audit.py) runs allocation and validates eligibility, unit capacity, and the value bridge. [reporting.py](reporting.py) writes the summary and the two CSVs. The cutoff, pricing scale, and paths are defined in [config.py](config.py).

## Reproduce the data extract

The research dataset spans December 2010 through early December 2011. This project keeps the complete months of October and November 2011. Extracted lines start **1 October inclusive** and end **1 December exclusive**. Reports cover November only. The compact two-month slice makes the audit quick to run offline, at the cost of excluding earlier sales. Exact duplicate-looking records and year-end outliers inside the date filter stay in their recorded order because the source gives no rule for deleting them.

`extract.py` reads the original UCI workbook inside the downloaded archive. Full extraction requires the optional `openpyxl` library. Source descriptions and original buyer and invoice numbers are discarded. Local `B…` and `I…` keys only preserve equality within this snapshot, and the original IDs have no role in generated reports. Prices are stored as integer increments of £0.0001 to keep reconciliation exact. [UCI download archive](https://archive.ics.uci.edu/static/public/352/online+retail.zip)

```powershell
python -m pip install openpyxl
python extract.py "path/to/online+retail.zip"
python audit.py
```

| Artifact | SHA-256 |
| --- | --- |
| Downloaded UCI archive | `f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b` |
| Included compressed snapshot | `62f773d005e68ed9646307ec14aff4ffbde142f6f9b22ebe22ce61b6d822e985` |

Source data by Daqing Chen, *Online Retail* (2015), UCI Machine Learning Repository. The tracked slice is an adaptation of that source. [Dataset and documentation](https://doi.org/10.24432/C5BW33) · [CC BY 4.0 license](https://creativecommons.org/licenses/by/4.0/)
