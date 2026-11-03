# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`01-template-inventory.md`](01-template-inventory.md) | What the 309-record HP Tuners template establishes byte for byte: record counts and integrity, the labels and axes written inside the tables, the values sitting at numeric ceilings, how the 208 coefficient-shaped grids repeat, and the seven parameter IDs bound to names by VCM Editor. Numbers only; what most of them mean is not established. |
| [`02-whats-needed.md`](02-whats-needed.md) | What comes next, in order. The five traction-control parameters are now bound and read; next is a closely matched stock calibration exported the same way. Logging comes after. |

Everything here renders to `html/`, one styled page per doc, built by
`render/docs.py`, with `html/index.html` as the entry point. The `.md` files
remain the source of truth.

This is a baseline inventory, not a tune recommendation. Nothing here has been
flashed, and nothing here supports changing a calibration value.
