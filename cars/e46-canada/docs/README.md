# docs/

Analysis and findings.

| File | What it covers |
|---|---|
| [`01-fuel-delivery-watkins-glen.md`](01-fuel-delivery-watkins-glen.md) | The 09:21 session lost fuel rail pressure seven times in its last 200 seconds and went lean at wide-open throttle each time; the 09:41 session does neither. Fuel delivery, not mixture — with each alternative ruled out by the data, and what the two logs cannot settle stated as such. |
| [`02-mxg-channel-mapping-checklist.md`](02-mxg-channel-mapping-checklist.md) | What would settle the one **probable** claim on the dash's pinout — that `Ch0N` is `Analog Input N`. Three items, cheapest first, and a list of what does NOT settle it. |
| `log-report-watkins-glen-0261.html` | **Generated** by `analysis/log_report.py` from the 09:21 log. What that session contains, what it says, and which checks could not run. |
| `log-report-watkins-glen-0265.html` | The same for the 09:41 log. |

The two log reports are HTML rather than markdown because nothing writes them by
hand — they are built straight from the log and its car profile. They are also
the one thing here a fresh clone cannot rebuild: the logs are local-only, so a
report has to be regenerated from the machine that holds them whenever a parser,
a check or `tools/log_profile.json` moves under it. See `CONVENTIONS.md`.

Everything else renders to `html/` — one styled page per doc, built by
`render/docs.py`, with `html/index.html` as the entry point. The `.md` files
remain the source of truth. That renderer belongs to no car.
