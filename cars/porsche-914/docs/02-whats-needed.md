# What is still needed, and what each item settles

Everything on the car's page is read from four files: two MaxxECU tunes, the
MXP's configuration and one MaxxECU log. These are the things those files
cannot say. Each item names what it settles, so it can be skipped if that
question does not matter. Most need MTune or RaceStudio and no car.

| # | Ask for | Why | What it settles |
|---|---|---|---|
| **1 — the big one** | A tune saved from the ECU as it is now: MTune connected to the car, File → Save As, the `.MaxxECU-save` file. | The ECU reports firmware 1.153; the newest committed tune is 1.149 and already 27 settings behind what the car ran in April 2025. See [`01-dash-log-2026-10-26.md`](01-dash-log-2026-10-26.md). | Every tune value on the car's page becomes the car's current tune instead of an older one. |
| **2 — on the car** | Check Lambda A: sensor plugged in, heater powered, no wiring damage. A short log or a screenshot of the live value at idle afterwards. | It read a flat 2.4 for most of the 26 Oct session while closed loop added +5% fuel. | Whether the sensor failed. Until then, closed-loop fuelling is chasing a bad reading. |
| **3 — mostly done** | AiM's technical sheets for the MXP and the EPM08 arrived 27 Oct 2026 and are transcribed into `data/aim-mxp-1.3-pinout.json` and `data/aim-epm08-pinout.json`, now on the car's page. Two things remain. **(a)** A photo of the dash's label, or RaceStudio's device information. **(b)** With the dash live and the engine off, unplug one sensor at a time and note which channel goes open. Channel Expander, LambdaCAN and K8 sheets are still optional. | (a) The sheet is the MXP **1.3**'s, and the configuration names the dash only "MXP"; an earlier MXP may be wired differently. (b) The configuration ties each channel to a physical input index (Ch01–Ch08 are 0–7), but that index 0 is the sheet's "Analog Input 1" is AiM's numbering read in order, not stated. | (a) Whether the MXP pin functions on the page apply at all — they are probable until then. (b) Which pin each sensor is on, directly. The EPM08 does not need (a): the configuration names it "EPM08". Its output-to-pin match is by name and probable; switching one output from RaceStudio and watching its LED settles it. |
| **4** | A photo of the ECU's label. | The tune says hardware "RACE"; the page assumes the GEN1 RACE pinout. | Whether the ECU connector tables are the right ones. |
| **5** | One MTune screenshot of the output configuration (GPO/AUX outputs). | The tune sets `GPO PinFunc AUX 9 = 91`, and GEN1 RACE has no pin for AUX 9. The AUX-to-GPO numbering is also only probable. | Whether AUX 9 drives anything, and the output pin joins. |
| **6 — small** | MTune screenshots of the option settings that matter: Engine Type, Trigger Wheeltype, Fuel Inj Type. | The tune stores options as numbers; their labels are compiled into MTune. | Names instead of numbers on the page. |
| **7 — small** | The unit MTune shows for fuel pressure in a log. | The MaxxECU log does not state pressure units. | Pressure values in log reports. |

When an item lands, the file goes into `source/` or `logs/` with
`garage.py add-source` / `add-log`, and the status it settles moves in the
same commit.
