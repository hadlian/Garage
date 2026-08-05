# ecu/

What the M150 is configured to do — kept apart from `../data/`, which is what is
*wired*. They are different facts about the car and the schematic is only one
reader of either.

| | |
|---|---|
| `resources.json` | The data. `assignments` is keyed by physical resource; `functions.bound` by assignable function. |
| `build.py` | `python3 cars/m3/ecu/build.py` — renders `resources.html` |
| `resources.html` | **Generated.** The worksheet. Open it at the car. |

## The two directions

`assignments` maps a **physical resource** — `Analogue Temperature Input 5` — to
what the calibration does with it. That is the direction the pinout schematic
joins onto harness pins, because a harness pin knows its resource.

`functions.bound` maps an **assignable function** — `Airbox.Temperature.Sensor
Resource` — to the physical resource it is bound to. That is the direction M1
Tune shows you.

They are one map read from either end. Fill the functions side: it is the screen
you are actually looking at, and the names are parsed rather than typed, so they
cannot be misspelled.

## Where the list comes from

The 333 function names are **firmware** knowledge, not this car's. Every M150
running GPRP Pro 01.06.0552 exposes the same set, so they live once in
`formats/m1_io_resources.json` and this car records only the bindings.

Both builders check the two against each other and refuse to run if they
disagree — wrong parameter, missing parameter, or a firmware the format map does
not describe. Regenerate the list with:

```bash
python3 parsers/motec_m1pkg.py "cars/m3/source/GPRP Pro (M150) [01.06.0552, July 2022] T1 , FRANK M3 S54.m1pkg-archive" --resources
```

## Why it is empty

Neither side is recoverable from any file on this car. The M1 package carries
the parameter list and an encrypted calibration section; nothing readable in it
says which resource is bound to which function. It has to be read off the ECU
over Ethernet with M1 Tune — **Input/Output Resources**.

A blank value means *Not in Use*, which is meaningful rather than missing. Fill
the page completely; a half-filled map reports every unfilled wired pin as a
discrepancy.
