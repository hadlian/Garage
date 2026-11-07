# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`01-template-inventory.md`](01-template-inventory.md) | What the 309-record HP Tuners template establishes byte for byte: record counts and integrity, the labels and axes written inside the tables, the values sitting at numeric ceilings, how the 208 coefficient-shaped grids repeat, and the 15 parameter IDs directly confirmed by VCM Editor. Numbers only; what most of them mean is not established. |
| [`02-whats-needed.md`](02-whats-needed.md) | What comes next, in order. The stock and wider comparisons are done; next is logging, with single-parameter templates as needed. |
| [`03-stock-comparison.md`](03-stock-comparison.md) | The validated comparison with a stock read of the same car: which records differ, which match, ECM torque intervention kept apart from EBCM brake intervention, and the 16 downgraded candidates, labelled as not independently confirmed. |
| [`04-wider-comparison.md`](04-wider-comparison.md) | The wider comparison with stock: confirmed findings, inferences and unresolved items kept apart, including the 12050 and 20090 confirmations, the Grand Sport ratio check and the unexplained tune-side ratios. |

Everything here renders to `html/`, one styled page per doc, built by
`render/docs.py`, with `html/index.html` as the entry point. The `.md` files
remain the source of truth.

This is a baseline inventory, not a tune recommendation. Nothing here has been
flashed, and nothing here supports changing a calibration value.
