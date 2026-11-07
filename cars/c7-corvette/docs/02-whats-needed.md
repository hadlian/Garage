# What is still needed, and what each item settles

Everything on the car's page is read from one VCM Editor template. 15 of its
309 IDs are directly confirmed, and 16 more names are downgraded candidates. These are the things that file cannot say, in
the order they should be done. None of them changes or flashes the tune.

| # | Ask for | Why | What it settles |
|---|---|---|---|
| **1 — done 3 Nov 2026** | Five single-parameter templates in VCM Editor, one each for `TCS Enable ECT`, `Delivered Torque Max`, `BTM disabled by TCS`, `Brake Torque Limit` and `Brake Torque Limit Mult`. Each is a new template holding only that parameter, saved as `.htt`. | These five bear directly on how traction control and brake torque management behave. The names export lists them but carries no IDs, so none of them can be found in the 309-record template yet. | Each parameter's ID: 2861, 2869, 289, 12872, 12869, now in `car.json`. |
| **2 — done** | Parse each template and check its record count. | A one-record template binds its name to that record's ID. VCM Editor may add dependency records; if a template holds more than one, compare it against an empty or baseline template to find the selected parameter. | That each binding is real, not assumed. |
| **3 — done** | Read the five bound IDs out of `source/c7-corvette-torque-management.htt`. | Their values are already in this export, unnamed. | The car's values for those five, in [`01-template-inventory.md`](01-template-inventory.md). |
| **4 — done 3 Nov 2026** | A stock read of the same car, exported with the same 309-parameter selection. | Values at numeric ceilings may be factory or tuner; only stock can tell. | Which records differ from stock: see [`03-stock-comparison.md`](03-stock-comparison.md). |
| **5 — done 6 Nov 2026** | A wider template from the tune and the same selection from the stock read, with its names export, covering the other changed parameters: spark, knock, power enrichment, rev limits, airflow and throttle first. | VCM Editor's Compare lists 126 changed names across the tune; only 25 are in this template, so the other 101 have names but no values here. | Those parameters' values against stock: see [`04-wider-comparison.md`](04-wider-comparison.md). |
| **6 — as needed** | A single-parameter template for any candidate name a conclusion comes to depend on, for unbound IDs 20265, 2068, 2069 and 20005, and for other names as questions need them: `Max Engine Torque Limit`, `Driver Demand Calculated VSS`, `Driver Demand Torque Shaping`, `Driver Demand NV Ratio`, `Pass By Torque Torque Limit`. | The 16 candidates are not independently confirmed and record order varies between exports, so they can't support a conclusion. Most of the template stays unnamed. | Confirmed names where they matter. |
| **7 — next** | VCM Scanner and CAN logs from normal driving: rpm, speed, gear, pedal and throttle; requested and delivered torque with limit and reduction sources; airmass, MAP, MAF and temperatures; cam positions; spark and knock retard; traction control and ABS activity, brake pressure and wheel speeds. | Whether any limit ever acts on the car, and what traction control actually requests. | Behaviour, not just settings. Any loaded testing only on a suitable dyno or closed course with an experienced operator. |

When an item lands, the file goes into `source/` with `garage.py add-source`
(or, for a binding, into `car.json`'s `bindings` with its evidence), and the
row it settles moves in the same commit.
