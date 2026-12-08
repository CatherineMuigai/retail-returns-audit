# November retail cancellation audit

Complete November 2011 reporting month · October 2011 included in match history

**£26,670.88 unresolved across 315 credit lines.** Start with the largest unresolved entries by stock code. Confirm how fee and adjustment codes are posted with finance before treating them as merchandise returns.

## Signed ledger bridge

| Line class | Count | Signed value |
| --- | --- | --- |
| Positive invoice lines | 83,369 | £1,509,496.33 |
| Cancellation credits | 1,076 | £-47,740.08 |
| Other ledger exceptions | 266 | £0.00 |
| Source net line value | 84,711 | £1,461,756.25 |

These are signed invoice-line values in sterling. The ledger includes non-merchandise codes. Cash collected, refunds paid and goods physically returned require other records.

| Other ledger exception | Lines | Signed value |
| --- | --- | --- |
| Zero unit price | 266 | £0.00 |

## Cancellation credit review

The rule allocated **£21,069.20** of **£47,740.08** in cancellation credits to eligible earlier invoice lines. **55.9%** of the recorded credit value stayed unresolved. 9 credit lines were partly allocated. Each allocation is an audit candidate.

![Unresolved cancellation credit value and line counts](credit-exceptions.svg)

| Unresolved reason | Credit lines | Unresolved value |
| --- | --- | --- |
| Missing buyer reference | 23 | £18,330.44 |
| No eligible earlier sale in slice | 280 | £8,125.10 |
| Insufficient earlier units | 12 | £215.34 |

| Highest-value unresolved stock codes | Credit lines | Unresolved value | Share of unresolved value |
| --- | --- | --- | --- |
| AMAZONFEE | 2 | £14,163.40 | 53.1% |
| CRUK | 4 | £3,393.33 | 12.7% |
| M | 11 | £2,205.30 | 8.3% |
| 22635 | 2 | £637.50 | 2.4% |
| BANK CHARGES | 2 | £517.27 | 1.9% |

With only November history, the same rules leave **£31,240.87** unresolved. Including October lowers that by **£4,569.99**. Earlier invoices outside the supplied slice and different prices can leave valid credits unlinked.

## Controls

| Control | Difference or violation count |
| --- | --- |
| Source signed value minus classified bridge | 0 |
| Credit value minus matched and unresolved value | 0 |
| Month credit lines minus reviewed lines | 0 |
| Sale lots allocated above source quantity | 0 |
| Allocation rows violating identity, price or strict time order | 0 |
| Credit rows failing unit conservation or allocation tie-out | 0 |

Open the [ranked review queue](credit-exceptions.csv) or the [candidate allocation trail](credit-allocations.csv) to trace a line.

Source: Daqing Chen, *Online Retail* (2015), UCI Machine Learning Repository, [DOI 10.24432/C5BW33](https://doi.org/10.24432/C5BW33), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
