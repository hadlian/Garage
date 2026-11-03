# What is still needed, and what each item settles

Everything on the car's page is read from one VCM Editor template. Seven of
its 309 IDs are bound to names. These are the things that file cannot say, in
the order they should be done. None of them changes or flashes the tune.

| # | Ask for | Why | What it settles |
|---|---|---|---|
| **1 — done 3 Nov 2026** | Five single-parameter templates in VCM Editor, one each for `TCS Enable ECT`, `Delivered Torque Max`, `BTM disabled by TCS`, `Brake Torque Limit` and `Brake Torque Limit Mult`. Each is a new template holding only that parameter, saved as `.htt`. | These five bear directly on how traction control and brake torque management behave. The names export lists them but carries no IDs, so none of them can be found in the 309-record template yet. | Each parameter's ID: 2861, 2869, 289, 12872, 12869, now in `car.json`. |
| **2 — done** | Parse each template and check its record count. | A one-record template binds its name to that record's ID. VCM Editor may add dependency records; if a template holds more than one, compare it against an empty or baseline template to find the selected parameter. | That each binding is real, not assumed. |
| **3 — done** | Read the five bound IDs out of `source/c7-corvette-torque-management.htt`. | Their values are already in this export, unnamed. | The car's values for those five, in [`01-template-inventory.md`](01-template-inventory.md). |
| **4 — next: the comparison** | The same five-parameter selection exported from the closest stock calibration available: an E92A controller, a 2017 LT1 Corvette with the manual transmission, preferably OS `12678648`, with matching segment IDs where possible. | Values at numeric ceilings (see [`01-template-inventory.md`](01-template-inventory.md)) may be factory or tuner; only stock can tell. | Which of the five differ from stock, and by how much. Confirm the IDs match with the same single-parameter method on the stock file. Compare stored values by parameter ID first; with the same OS and parameter definitions, display units are secondary. Still use the same VCM Editor installation and settings and record the displayed unit beside every value. A unit-settings screenshot would document the suffix inconsistency but is not needed before the stock export. |
| **5 — later** | More single-parameter templates as questions need them: `Max Engine Torque Limit`, the Driver Demand tables (`Driver Demand - A`, `- B`, `- C`, `- Reduced Power`, `Torque Shaping`, `Calculated VSS`, `NV Ratio`), `Pass By Torque Torque Limit`, and the torque-model coefficients `Engine Torque Coeff AirmassSq A/B/D`, `Exhaust Cam Angle Map` and `EQ Ratio`. | The rest of the template stays unnamed until then. | Names for the remaining tables that matter. |
| **6 — after the comparison** | VCM Scanner and CAN logs from normal driving: rpm, speed, gear, pedal and throttle; requested and delivered torque with limit and reduction sources; airmass, MAP, MAF and temperatures; cam positions; spark and knock retard; traction control and ABS activity, brake pressure and wheel speeds. | Whether any limit ever acts on the car, and what traction control actually requests. | Behaviour, not just settings. Any loaded testing only on a suitable dyno or closed course with an experienced operator. |

When an item lands, the file goes into `source/` with `garage.py add-source`
(or, for a binding, into `car.json`'s `bindings` with its evidence), and the
row it settles moves in the same commit.
