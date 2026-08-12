# M800 calibration inventory — Z4 config 12_19_25test

Generated 2026-08-11 by `tools/e35_inventory.py` from `C:\Motec\M800-v35\Z4 config 12_19_25test.e35` — regenerate rather than edit.

## Identity

- file: `Z4 config 12_19_25test.e35`, 73728 bytes, md5 `8d211c51fef803faf3e100299d71e265`
- internal config name: **Z4 config 12_19_25test**
- vs `Z4 config 12_19_25test.e35`: identical
- vs `Z4 LambdaChange.e35`: 21 bytes differ
- vs `save4.e35`: 26 bytes differ
- vs `AxisAttrib.e35`: 34 bytes differ
- rev limit: **8500 RPM** *(status: probable)*

## Fuel Main

*status: confirmed*

- x axis **RPM** at `0x0AC74`, 19 sites, source *stored* — attribution *confirmed*
- y axis **Effcy %** at `0x0ACC4`, 14 sites, source *stored* — attribution *confirmed*

```
Fuel Main (% IJPU)  —  14 x 19 sites
             RPM
 Effcy %       0    500   1000   1500   2000   2500   3000   3500   4000   4500   5000   5500   6000   6500   7000   7500   8000   8500   9000
     100    38.9   40.6   42.4   41.6   43.6   48.8   56.5   59.5   60.5   68.5   67.0   65.5   65.5   67.0   70.5   70.5   69.0   64.5   54.4
      90    38.9   40.6   42.4   41.2   43.6   49.0   56.5   58.5   59.0   67.0   65.0   64.0   64.0   64.5   67.5   67.5   66.0   62.0   54.1
      80    38.9   40.6   42.4   40.8   43.0   48.4   55.0   56.5   57.5   64.5   63.0   62.0   61.5   62.0   64.5   64.0   62.5   59.0   52.9
      70    38.9   40.6   42.4   40.6   42.8   48.0   53.0   55.5   56.0   61.0   60.0   59.5   58.5   58.0   59.5   59.0   56.5   55.0   50.4
      60    38.9   40.6   42.4   41.4   42.6   47.4   51.5   53.5   53.5   55.5   55.0   54.5   54.0   53.5   53.0   52.3   50.3   48.3   45.9
      50    38.9   40.6   42.4   42.0   42.6   45.6   49.0   49.6   49.4   50.1   50.0   49.2   48.8   47.8   47.7   45.8   43.8   41.8   41.0
      40    37.1   39.6   40.2   40.6   40.2   42.0   46.5   45.8   45.8   45.9   45.4   44.1   41.4   40.0   39.3   38.3   37.1   35.7   34.4
      30    32.6   34.8   36.9   36.9   36.2   38.6   42.4   41.0   39.2   37.4   37.0   37.0   35.5   33.9   31.9   30.0   28.6   27.4   26.2
      20    31.0   32.0   32.0   31.0   29.7   29.4   30.2   30.2   28.3   26.2   25.2   25.5   23.8   22.5   20.6   20.2   19.3   18.8   17.6
      15    29.0   28.0   26.9   25.0   23.6   23.6   25.9   25.0   23.0   21.5   21.3   20.6   19.3   18.9   18.6   18.2   17.8   17.4   17.0
      10    26.5   24.8   23.0   21.2   19.6   18.7   18.8   19.0   17.5   16.5   16.4   16.2   16.0   15.8   15.7   15.5   15.3   15.2   15.0
       5    22.8   20.8   18.8   16.9   12.5   13.5   14.7   12.9   12.0   12.0   12.0   12.0   12.0   12.0   12.0   12.0   12.0   12.0   12.0
       2    19.3   17.1   16.9   14.7   10.6    9.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0    8.0
       0    16.5   14.0   11.9   10.6    7.7    6.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0
```

## Lambda Table

*status: confirmed*

- x axis **RPM** at `0x0C398`, 10 sites, source *stored* — attribution *probable*
- y axis **Load %** at `0x0C3C0`, 11 sites, source *stored* — attribution *probable*

```
Lambda Table (lambda)  —  11 x 10 sites
             RPM
  Load %     500   1000   2000   3000   4000   5000   6000   7000   8000   9000
      90    0.88   0.88   0.88   0.88   0.88   0.88   0.87   0.87   0.87   0.87
      80    0.88   0.88   0.88   0.88   0.88   0.88   0.87   0.87   0.87   0.87
      70    0.89   0.89   0.88   0.88   0.88   0.88   0.88   0.88   0.88   0.88
      60    0.89   0.89   0.89   0.89   0.89   0.89   0.89   0.89   0.89   0.89
      50    0.90   0.90   0.90   0.90   0.90   0.89   0.89   0.89   0.89   0.89
      40    0.90   0.90   0.90   0.90   0.90   0.89   0.89   0.89   0.89   0.89
      30    0.90   0.90   0.90   0.90   0.90   0.89   0.89   0.89   0.89   0.89
      20    0.94   0.94   0.94   0.93   0.91   0.90   0.89   0.89   0.89   0.89
      10    0.99   0.99   0.99   0.98   0.95   0.92   0.90   0.90   0.90   0.90
       5    1.00   1.00   1.00   1.00   0.96   0.93   0.93   0.93   0.93   0.93
       0    1.00   1.00   1.00   1.00   0.96   0.93   0.93   0.93   0.93   0.93
```

## Fuel AT Comp

*status: confirmed*

- x axis **AT C** at `0x0AFD8`, 26 sites, source *stored* — attribution *confirmed*
- y axis **Effcy %** at `0x0B00C`, 5 sites, source *stored* — attribution *candidate*

```
Fuel AT Comp (% trim)  —  5 x 26 sites
            AT C
 Effcy %     -50    -40    -30    -20    -10      0     10     20     30     40     50     60     70     80     90    100    110    120    130    140    150    160    170    180    190    200
     100    17.0   14.0   10.5    7.5    5.5    4.0    2.0    0.0   -2.0   -4.0   -6.0   -8.0   -9.5  -11.0  -11.5  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0
      75    17.0   14.0   10.5    7.5    5.5    4.0    2.0    0.0   -2.0   -4.0   -6.0   -8.0   -9.5  -11.0  -11.5  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0
      50    17.0   14.0   10.5    7.5    5.5    4.0    2.0    0.0   -2.0   -4.0   -6.0   -8.0   -9.5  -11.0  -11.5  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0
      25    17.0   14.0   10.5    7.5    5.5    4.0    2.0    0.0   -2.0   -4.0   -6.0   -8.0   -9.5  -11.0  -11.5  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0
       0    17.0   14.0   10.5    7.5    5.5    4.0    2.0    0.0   -2.0   -4.0   -6.0   -8.0   -9.5  -11.0  -11.5  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0  -12.0
```

## Fuel ET Comp

*status: confirmed*

- x axis **ET C** at `0x0B022`, 26 sites, source *stored* — attribution *probable*
- y axis **Effcy %** at `0x0B056`, 5 sites, source *stored* — attribution *candidate*

```
Fuel ET Comp (% trim)  —  5 x 26 sites
            ET C
 Effcy %     -50    -40    -30    -20    -10      0     10     20     30     40     50     60     70     80     90    100    110    120    130    140    150    160    170    180    190    200
     100    80.0   72.0   63.0   55.0   45.0   35.0   22.0   14.0   10.0    6.0    4.0    2.0    0.0    0.0    0.0    0.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0
      75    80.0   72.0   63.0   55.0   45.0   35.0   22.0   14.0   10.0    6.0    4.0    2.0    0.0    0.0    0.0    0.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0
      50    80.0   72.0   63.0   55.0   45.0   35.0   22.0   14.0   10.0    6.0    4.0    2.0    0.0    0.0    0.0    0.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0
      25    80.0   72.0   63.0   55.0   45.0   35.0   22.0   14.0   10.0    6.0    4.0    2.0    0.0    0.0    0.0    0.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0
       0    80.0   72.0   63.0   55.0   45.0   35.0   22.0   14.0   10.0    6.0    4.0    2.0    0.0    0.0    0.0    0.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0    5.0
```

## Ign AT Comp

*status: confirmed*

- x axis **AT C** at `0x0B92C`, 18 sites, source *stored* — attribution *probable*
- y axis **Load %** at `0x0B960`, 5 sites, source *stored* — attribution *candidate*

```
Ign AT Comp (deg)  —  5 x 18 sites
            AT C
  Load %     -50    -40    -30    -20    -10      0     10     20     30     40     50     60     70     80     90    100    110    120
     100     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0   -0.5   -1.5   -2.0   -3.0   -4.0   -6.0   -8.0   -8.5   -9.0
      75     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0   -1.0   -1.5   -2.0   -2.5   -4.0   -5.5   -5.5   -6.0
      50     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0   -0.5   -0.5   -0.5   -1.5   -2.0   -2.5   -3.0   -3.0
      25     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
       0     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
```

## Ign ET Comp

*status: confirmed*

- x axis **ET C** at `0x0B976`, 20 sites, source *stored* — attribution *probable*
- y axis **Load %** at `0x0B9AA`, 5 sites, source *stored* — attribution *candidate*

```
Ign ET Comp (deg)  —  5 x 20 sites
            ET C
  Load %     -50    -40    -30    -20    -10      0     10     20     30     40     50     60     70     80     90    100    110    120    130    140
     100     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
      75     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
      50     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
      25     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
       0     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
```

## Ign MAP Comp

*status: confirmed*

- x axis **MAP kPa?** at `0x0AFD8`, 26 sites, source *stored* — attribution *candidate*
- y axis **Load %** at `0x0B00C`, 5 sites, source *stored* — attribution *candidate*

```
Ign MAP Comp (deg)  —  5 x 26 sites
         MAP kPa?
  Load %     -50    -40    -30    -20    -10      0     10     20     30     40     50     60     70     80     90    100    110    120    130    140    150    160    170    180    190    200
     100     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
      75     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
      50     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
      25     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
       0     0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0    0.0
```

## Ign Main

*status: confirmed*

- x axis **RPM** at `0x0AF5C`, 20 sites, source *stored* — attribution *probable*
- y axis **Load %** at `0x0AF84`, 11 sites, source *default* — attribution *confirmed*

```
Ign Main (deg BTDC)  —  11 x 20 sites
             RPM
  Load %       0    500   1000   1500   2000   2500   3000   3500   4000   4500   5000   5500   6000   6500   7000   7500   8000   8500   9000   9500
     100    11.0   11.0   15.0   15.0   17.0   19.0   21.0   24.0   26.0   27.0   28.0   28.0   28.0   28.0   28.0   28.5   29.0   29.0   29.0   27.0
      90    11.0   11.0   15.0   15.0   17.0   19.0   21.0   24.0   26.0   27.0   28.0   28.0   28.0   28.0   28.0   28.5   29.0   29.0   29.0   27.0
      80    11.0   11.0   15.0   15.0   17.0   19.0   21.0   24.0   26.0   27.0   28.0   28.0   28.0   28.0   28.0   28.5   29.0   29.0   29.0   27.0
      70    11.0   11.0   15.0   15.0   17.0   19.0   21.0   24.0   26.0   27.0   28.0   28.0   28.0   28.0   28.0   28.5   29.0   29.0   29.0   27.0
      60    11.0   11.0   15.0   15.0   17.0   19.0   21.0   24.0   26.0   27.0   28.0   28.0   28.0   28.0   28.0   28.5   29.0   29.0   29.0   27.0
      50    11.0   11.0   15.0   15.0   17.0   19.0   21.0   24.0   26.0   27.0   28.0   29.0   28.0   28.0   28.0   28.5   29.0   29.0   29.0   27.0
      40    11.0   11.0   15.0   15.0   17.0   19.0   23.0   26.0   28.0   30.0   30.0   30.0   30.0   30.0   30.0   30.0   30.0   30.0   30.0   30.0
      30    11.0   11.0   15.0   15.0   17.0   19.0   25.0   28.0   30.0   32.0   32.0   32.0   32.0   32.0   32.0   32.0   32.0   32.0   32.0   32.0
      20    11.0   15.0   15.0   15.0   17.0   19.0   27.0   30.0   32.0   34.0   34.0   34.0   34.0   34.0   34.0   34.0   34.0   34.0   34.0   34.0
      10    11.0   15.0   15.0   14.0   12.0   19.0   29.0   32.0   34.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0
       0    11.0   15.0   15.0   14.0   12.0   19.0   31.0   34.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0   36.0
```

## Mapped fields

| Field | Offset | Status | Value |
|---|---|---|---|
| CAN 0 Address | `0x00034` | confirmed | 1520 |
| CAN 1 Address | `0x0014C` | confirmed | 1522 |
| CAN 2 Address | `0x0014E` | probable | 240 |
| Rev limit (RPM) | `0x00002` | probable | 8500 |
| Fuel Injection Timing — 1-D vs RPM | `0x01F92` | confirmed | 1000 1000 1100 1400 1800 2400 2800 2800 2900 2900 3200 3200 3200 3200 3200 3200 3200 3200 3200 3300 |
| Ign Accel Clamp — 1-D vs RPM | `0x05351` | confirmed | 0x00 0x00 0x0A 0x12 0x14 0x12 0x0F 0x00 |
| A fuel compensation table, all zero — which one is NOT established | `0x02FDE` | candidate | 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 |
| Unattributed — 8-value RPM-shaped curve after the Lambda Table | `0x00FDA` | candidate | 500 600 700 825 882 900 900 900 |
| LA1 characteristic table — lambda values | `0x01006` | confirmed | 500 550 600 650 700 750 800 850 900 950 1000 1050 1100 1150 1200 1250 1300 1350 1400 1450 1500 1550 1600 1650 1700 1750 |
| LA2 characteristic table — lambda values | `0x0103A` | probable | 500 550 600 650 700 750 800 850 900 950 1000 1050 1100 1150 1200 1250 1300 1350 1400 1450 1500 1550 1600 1650 1700 1750 |
| Unattributed — lambda-shaped pair before Ign Main | `0x0106E` | candidate | 935 895 |
| Unidentified 20x11 fuel-ish table, RPM-indexed (schema-typed, screen NOT found) | `0x057B4` | candidate | 0x3C 0x2E 0x24 0x1F 0x1B 0x18 0x15 0x13 0x12 0x11 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 |
| Ign Comp 2 / Comp 1 / EMAP Comp — three one-row tables, REVERSED menu order | `0x047BB` | confirmed | 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 |
| Gear Comp — per-gear ignition trim | `0x05265` | confirmed | 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 |
| Digital and switch input function table | `0x06FA4` | confirmed | 0x01 0x01 0x01 0x01 0x00 0x00 0x00 0x00 0x10 0x00 |
| Firing order — one slot per cylinder | `0x02CB9` | probable | 0x01 0x05 0x03 0x06 0x02 0x04 0x00 0x00 0x00 0x00 0x00 0x00 |
| Input resource assignment — THE PINOUT, one byte per channel at 0x08932 + channel id | `0x08933` | confirmed | 0x07 0x03 0x02 0x04 0x0C 0x0E 0x00 0x00 0x00 0x00 0x0F 0x08 0x0D 0x00 0x00 0x00 0x00 0x05 0x00 0x10 0x21 0x22 0x23 0x24 0x25 0x26 0x00 0x00 0x07 0x09 0x0B 0x00 0x00 0x06 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x00 0x11 0x12 0x13 0x14 0x00 0x00 |
| Input filter array — one byte per channel, index = channel id - 1 | `0x08973` | confirmed | 0x03 0x03 0x08 0x0A 0x08 0x08 0x01 0x01 0x0A 0x0A 0x05 0x05 0x02 0x05 |
| Input Diag Lo / Diag Hi arrays (millivolts), sentinel 0x8000/0x7FFF when unset | `0x08B36` | probable | 100 100 100 100 100 100 32768 32768 32768 32768 100 100 100 32768 32768 32768 32768 64536 32768 100 32768 32768 32768 32768 32768 32768 32768 32768 100 100 100 32768 32768 0 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 32768 0 0 0 0 0 0 0 4900 4900 4900 4900 4900 4900 32767 32767 32767 32767 4900 4900 4900 32767 32767 32767 32767 6000 32767 4900 32767 32767 32767 32767 32767 32767 32767 32767 4900 4900 4900 32767 32767 6000 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 32767 0 0 0 0 0 0 0 |
| Lambda sensor setting, per sensor | `0x0603E` | probable | 0x08 0x08 |
| Lambda block, second paired value | `0x06046` | candidate | 0x64 0x64 |
| Auxiliary output function | `0x06F8E` | confirmed | aux1: **Drive by Wire (Aux1 only - uses Aux2 also)**; aux2: **Drive by Wire Idle Speed Control (Aux2 only)**; aux3: **Lambda Sensor Heater**; aux4: **Lambda Sensor Heater**; aux5: **Fuel Pump**; aux6: **Aux Table**; aux7: unset; aux8: unset |
| Unattributed - moved with the aux 5 edit | `0x00330` | candidate | 0x1E |
| Unattributed - toggles 0x00 <-> 0x03 | `0x06FD5` | candidate | 0x00 |
| RPM axis for the unidentified table at 0x057B4 | `0x0BD8E` | probable | 900 1000 1100 1200 1300 1400 1500 1600 1700 1800 0 0 0 0 0 0 0 0 0 0 |

## Custom data sets (channel selection)

79 entries across 2 populated sets. Ids are ZERO-BASED into ECU Manager's own channel list (`formats/e35_names.json`) — id 0 is RPM. Ids past the end of that run stay bare rather than being guessed at.

- set 0: 0·RPM, 391, 2·Manifold Pressure, 3·Inlet Air Temp, 4·Engine Temp, 5·Lambda 1, 6·Lambda 2, 7·Exhaust Man Pressure, 8·Mass Air Flow, 10·Fuel Temp, 11·Fuel Pressure, 12·Oil Temp, 13·Oil Pressure, 18·Gear Sensor Voltage, 20·Gear Shift Force, 21·Exhaust Gas Temp 1, 22·Exhaust Gas Temp 2, 34·User Channel 1, 35·User Channel 2, 36·User Channel 3, 37·User Channel 4, 58·Battery Voltage, 59·ECU Internal Temp, 56·Left Ground Speed, 57·Right Ground Speed, 54·Left Drive Speed, 55·Right Drive Speed, 75·Drive Speed, 76·Ground Speed, 77·Wheel Slip, 78·TC Slip Aim Value, 80·TC Launch Aim RPM, 94·La1 Short Term Trim, 95·La2 Short Term Trim, 96·La1 Long Term Trim, 97·La2 Long Term Trim, 5·Lambda 1, 6·Lambda 2, 108·Fuel Cut Level Total, 109·Ign Cut Level Total, 311·Knock 3, 69·Load Point, 70·Efficiency Point, 117·Fuel Used, 136·Aux Out1 Duty Cycle, 137·Aux Out2 Duty Cycle, 138·Aux Out3 Duty Cycle, 139·Aux Out4 Duty Cycle
- set 1: 140·Aux Out5 Duty Cycle, 141·Aux Out6 Duty Cycle, 142·Aux Out7 Duty Cycle, 143·Aux Out8 Duty Cycle, 115·Fuel Actual Pulse W, 116·Fuel Effective PW, 120·Fuel Inj Duty Cycle, 68·Gear, 66·Sync Relative Position, 244·Fuel 2 Indiv Trim, 245·Fuel 3 Indiv Trim, 193·Error Group 13, 194·Error Group 14, 195·Error Group 15, 196·Error Group 16, 197·Error Group 17, 198·Error Group 18, 199·Error Group 19, 200·Error Group 20, 201·Error Group 21, 202·Error Group 22, 206·Error Group 26, 220·Fuel Second Offset, 221·Fuel Second Percent, 222·Fuel MAP Comp, 223·Fuel EMAP Comp, 224·Fuel BAP Comp, 225·Fuel AT Comp, 226·Fuel ET Comp, 30·Throttle Pos Driver, 31·Throttle Pos Driver2

## Schema-typed structures — the exe's map of this file

575 records from `formats/e35_schema.json` (368 zero, 4 uniform, 2 flat-rows, 201 shaped). Typed, not named — the table below lists only records holding shaped data or differing from factory, which is where the remaining meaning lives. Read any of them with `e35_tables.py --block <offset>`.

| Offset | Shape | Scale | State | Tuned | Name (if mapped) |
|---|---|---|---|---|---|
| `0x00024` | 1x1x2B | 0.1 | uniform | yes |  |
| `0x0002A` | 1x1x2B | 0.1 | uniform | yes |  |
| `0x0003A` | 64x1x2B | 1 | shaped | yes | Custom data sets - channel selection, 8 sets of 16 |
| `0x000BA` | 64x1x2B | 1 | shaped | yes |  |
| `0x00186` | 26x1x2B | 1 | shaped | yes |  |
| `0x001EE` | 11x11x2B | 1 | shaped | yes |  |
| `0x00578` | 11x11x2B | 0.1 | shaped | yes |  |
| `0x0066A` | 11x11x2B | 0.1 | shaped | yes |  |
| `0x0075C` | 11x11x2B | 1 | shaped | yes |  |
| `0x00858` | 20x11x2B | 0.1 | shaped | yes |  |
| `0x00B14` | 11x11x2B | 1 | shaped | yes |  |
| `0x00C1C` | 11x4x2B | 0.1 | shaped | yes |  |
| `0x00C7C` | 11x1x2B | 1 | shaped | yes |  |
| `0x00C92` | 11x1x2B | 0.1 | shaped | yes |  |
| `0x00CCA` | 11x1x2B | 0.1 | shaped | yes |  |
| `0x00CE0` | 11x1x2B | 0.1 | shaped | yes |  |
| `0x00CF6` | 11x1x2B | 0.1 | shaped | yes |  |
| `0x00D0C` | 11x1x2B | 0.1 | shaped | yes |  |
| `0x00D4E` | 11x8x2B | 0.001 | shaped | yes |  |
| `0x00E22` | 20x11x2B | 0.01 | shaped | yes | Lambda Table |
| `0x00FDA` | 11x1x2B | 0.1 | shaped | yes | Unattributed — 8-value RPM-shaped curve after the Lambda Table |
| `0x01006` | 26x1x2B | 0.001 | shaped | yes | LA1 characteristic table — lambda values |
| `0x0103A` | 26x1x2B | 0.001 | shaped | yes | LA2 characteristic table — lambda values |
| `0x01072` | 55x35x2B | 0.1 | shaped | yes | Ign Main |
| `0x01F92` | 20x11x2B | 0.1 | shaped | yes | Fuel Injection Timing — 1-D vs RPM |
| `0x0214A` | 20x11x2B | 0.1 | flat-rows | yes |  |
| `0x02302` | 40x24x2B | 0.1 | shaped | yes | Fuel Main |
| `0x02A92` | 8x8x2B | 0.01 | zero | yes |  |
| `0x02CB9` | 12x1x1B | 1 | shaped | yes | Firing order — one slot per cylinder |
| `0x02DA1` | 1x1x1B | 0.5 | uniform | yes |  |
| `0x02DA2` | 26x11x1B | 0.5 | shaped | yes | Fuel AT Comp |
| `0x02EC0` | 26x11x1B | 1 | shaped | yes | Fuel ET Comp |
| `0x03130` | 26x1x1B | 1 | shaped | yes |  |
| `0x03232` | 20x11x1B | 1 | shaped | yes |  |
| `0x033EA` | 20x11x1B | 1 | shaped | yes |  |
| `0x035A2` | 20x11x1B | 1 | shaped | yes |  |
| `0x03BB1` | 20x11x1B | 1 | shaped | yes |  |
| `0x03C8D` | 20x11x1B | 0.2 | shaped | yes |  |
| `0x03D69` | 11x11x1B | 1 | shaped | yes |  |
| `0x03EBE` | 20x11x1B | 0.2 | shaped | yes |  |
| `0x04013` | 11x11x1B | 1 | shaped | yes |  |
| `0x0408D` | 11x11x1B | 5 | shaped | yes |  |
| `0x04106` | 11x11x1B | 2 | shaped | yes |  |
| `0x0417F` | 20x11x1B | 1 | uniform | yes |  |
| `0x0425B` | 11x11x1B | 20 | shaped | yes |  |
| `0x042D4` | 11x11x1B | 20 | shaped | yes |  |
| `0x04369` | 20x11x1B | 1 | shaped | yes |  |
| `0x04461` | 26x11x1B | 0.5 | shaped | yes | Ign AT Comp |
| `0x0457F` | 26x11x1B | 0.5 | shaped | yes | Ign ET Comp |
| `0x05351` | 20x11x1B | 0.2 | shaped | yes | Ign Accel Clamp — 1-D vs RPM |
| `0x0542D` | 20x11x1B | 0.2 | shaped | yes |  |
| `0x05509` | 11x11x1B | 1 | shaped | yes |  |
| `0x0565E` | 20x11x1B | 0.2 | shaped | yes |  |
| `0x057B4` | 20x11x1B | 0.1 | shaped | yes | Unidentified 20x11 fuel-ish table, RPM-indexed (schema-typed, screen NOT found) |
| `0x05CF7` | 20x11x1B | 1 | zero | yes |  |
| `0x06043` | 11x11x1B | 0.01 | flat-rows | yes |  |
| `0x060BC` | 11x11x1B | 0.01 | shaped | yes |  |
| `0x0614E` | 8x8x1B | 1 | shaped | yes |  |
| `0x06226` | 11x1x1B | 0.01 | shaped | yes |  |
| `0x06856` | 20x1x1B | 0.1 | shaped | yes |  |
| `0x0686A` | 20x1x1B | 4 | shaped | yes |  |
| `0x06895` | 20x1x1B | 4 | shaped | yes |  |
| `0x06CFA` | 20x11x1B | 1 | shaped | yes |  |
| `0x07347` | 20x11x1B | 0.1 | shaped | yes |  |
| `0x0742A` | 20x11x1B | 1 | shaped | yes |  |
| `0x092A8` | 26x1x2B | 1 | shaped | no |  |
| `0x092DC` | 26x1x2B | 1 | shaped | yes |  |
| `0x09310` | 26x1x2B | 1 | shaped | no |  |
| `0x09344` | 26x1x2B | 1 | shaped | no |  |
| `0x09378` | 26x1x2B | 1 | shaped | no |  |
| `0x093AC` | 26x1x2B | 1 | shaped | no |  |
| `0x094B0` | 26x1x2B | 1 | shaped | yes |  |
| `0x094E4` | 26x1x2B | 1 | shaped | yes |  |
| `0x09518` | 26x1x2B | 1 | shaped | yes |  |
| `0x0961C` | 26x1x2B | 1 | shaped | yes |  |
| `0x09684` | 26x1x2B | 1 | shaped | yes |  |
| `0x096B8` | 26x1x2B | 1 | shaped | yes |  |
| `0x096EC` | 26x1x2B | 1 | shaped | yes |  |
| `0x09720` | 26x1x2B | 1 | shaped | yes |  |
| `0x09754` | 26x1x2B | 1 | shaped | yes |  |
| `0x09788` | 26x1x2B | 1 | shaped | yes |  |
| `0x097BC` | 26x1x2B | 1 | shaped | yes |  |
| `0x09858` | 26x1x2B | 1 | shaped | yes |  |
| `0x0988C` | 26x1x2B | 1 | shaped | yes |  |
| `0x098C0` | 26x1x2B | 1 | shaped | yes |  |
| `0x0995C` | 26x1x2B | 1 | shaped | yes |  |
| `0x09D6C` | 26x1x2B | 1 | shaped | yes |  |
| `0x09DA0` | 26x1x2B | 1 | shaped | yes |  |
| `0x09DD4` | 26x1x2B | 1 | shaped | yes |  |
| `0x09E08` | 26x1x2B | 1 | shaped | yes |  |
| `0x0AC74` | 40x1x2B | 1 | shaped | yes |  |
| `0x0ACC4` | 24x1x2B | 1 | shaped | yes |  |
| `0x0AF5C` | 20x1x2B | 1 | shaped | yes |  |
| `0x0AFD8` | 26x1x2B | 1 | shaped | yes |  |
| `0x0B00C` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B022` | 26x1x2B | 1 | shaped | yes |  |
| `0x0B056` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B11E` | 26x1x2B | 1 | shaped | yes |  |
| `0x0B186` | 26x1x2B | 1 | shaped | yes |  |
| `0x0B1BA` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B1E2` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B1F8` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B220` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B236` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B25E` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B274` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B29C` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B2B2` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B2DA` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B2F0` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B318` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B32E` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B356` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B36C` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B394` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B3AA` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B3D2` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B3E8` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B410` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B426` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B44E` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B464` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B48C` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B4D6` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B4EC` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B502` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B518` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B52E` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B556` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B56C` | 20x1x2B | 1 | shaped | yes |  |
| `0x0B610` | 55x1x2B | 1 | shaped | yes |  |
| `0x0B67E` | 35x1x2B | 1 | shaped | yes |  |
| `0x0B92C` | 26x1x2B | 1 | shaped | yes |  |
| `0x0B960` | 11x1x2B | 1 | shaped | yes |  |
| `0x0B976` | 26x1x2B | 1 | shaped | yes |  |
| `0x0B9AA` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BAA6` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BACE` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BAE4` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BB0C` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BB22` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BB4A` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BB60` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BB88` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BB9E` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BBC6` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BBDC` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BC04` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BC1A` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BC42` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BC58` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BC80` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BC96` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BCBE` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BCD4` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BCFC` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BD12` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BD3A` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BD50` | 20x1x2B | 1 | shaped | yes |  |
| `0x0BD78` | 11x1x2B | 1 | shaped | yes |  |
| `0x0BD8E` | 20x1x2B | 1 | shaped | yes | RPM axis for the unidentified table at 0x057B4 |
| `0x0C0CC` | 20x1x2B | 1 | shaped | yes |  |
| `0x0C10A` | 20x1x2B | 1 | shaped | yes |  |
| `0x0C148` | 11x1x2B | 1 | shaped | yes |  |
| `0x0C174` | 11x1x2B | 1 | shaped | yes |  |
| `0x0C1A0` | 20x1x2B | 1 | zero | yes |  |
| `0x0C1DE` | 20x1x2B | 1 | zero | yes |  |
| `0x0C21C` | 11x1x2B | 1 | zero | yes |  |
| `0x0C248` | 20x1x2B | 1 | shaped | no |  |
| `0x0C286` | 20x1x2B | 1 | zero | yes |  |
| `0x0C2C4` | 11x1x2B | 1 | zero | yes |  |
| `0x0C2F0` | 20x1x2B | 1 | zero | yes |  |
| `0x0C32E` | 20x1x2B | 1 | zero | yes |  |
| `0x0C36C` | 11x1x2B | 1 | zero | yes |  |
| `0x0C398` | 20x1x2B | 1 | shaped | yes |  |
| `0x0C3C0` | 11x1x2B | 1 | shaped | yes |  |
| `0x0C402` | 20x1x2B | 1 | shaped | yes |  |
| `0x0C440` | 26x1x2B | 1 | shaped | yes |  |
| `0x0C474` | 26x1x2B | 1 | shaped | yes |  |
| `0x0C4A8` | 26x1x2B | 1 | shaped | yes |  |
| `0x0C4E8` | 11x1x2B | 1 | shaped | yes |  |
| `0x0C816` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CA44` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CA6C` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CA82` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CAAA` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CAC0` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CAE8` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CAFE` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CB26` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CB3C` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CB64` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CB7A` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CBA2` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CC34` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CC60` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CC8C` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CCB4` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CCDC` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CD04` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CD2C` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CD54` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CD6A` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CD92` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CDA8` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CDD4` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CE00` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CE6E` | 20x1x2B | 1 | shaped | yes |  |
| `0x0CE96` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CEEE` | 11x1x2B | 1 | shaped | no |  |
| `0x0CF1A` | 11x1x2B | 1 | zero | yes |  |
| `0x0CF30` | 11x1x2B | 1 | zero | yes |  |
| `0x0CF46` | 11x1x2B | 1 | zero | yes |  |
| `0x0CF5C` | 11x1x2B | 1 | zero | yes |  |
| `0x0CF72` | 11x1x2B | 1 | zero | yes |  |
| `0x0CF88` | 11x1x2B | 1 | shaped | no |  |
| `0x0CFA6` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CFBC` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CFD2` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CFE8` | 11x1x2B | 1 | shaped | yes |  |
| `0x0CFFE` | 11x1x2B | 1 | shaped | yes |  |
| `0x0D1A0` | 11x1x2B | 1 | shaped | no |  |

## Candidates — located, not yet named

- `0x02FDE` A fuel compensation table, all zero — which one is NOT established: 26x11 u8 in the exe schema, immediately after Fuel ET Comp at the 0x11E stride the fuel comp block uses (0x02DA2 Fuel AT, 0x02EC0 Fuel ET, both confirmed by screenshot). All zero on this car and on the 4.0-litre. Its membership in the fuel comp family is solid; its identity is not.
- `0x00FDA` Unattributed — 8-value RPM-shaped curve after the Lambda Table: an idle-target-RPM-vs-temperature curve, or another small 1-D RPM function; one ECU Manager screen showing 825/882 would name it
- `0x0106E` Unattributed — lambda-shaped pair before Ign Main: aim-related per-sensor values, or the tail of the lambda block
- `0x057B4` Unidentified 20x11 fuel-ish table, RPM-indexed (schema-typed, screen NOT found): the exe schema types 0x057B4 as a 20x11 u8 x0.1 table (range 0..25); only ROW 0 is used, 10 sites, decaying with RPM: 6.0, 4.6, 3.6, 3.1, 2.7, 2.4, 2.1, 1.9, 1.8, 1.7 on the Z4 line, paired with the 10-site RPM axis at 0x0BD8E.
- `0x06046` Lambda block, second paired value: 0x64 0x64 (100/100) on every Z4 tune including Frank.e35, 00 00 on the 4.0 litre, 00 00 factory. Same 16-byte block as the field above and paired the same way.
- `0x00330` Unattributed - moved with the aux 5 edit: REVISED AGAIN 2026-08-11, and the previous revision was wrong. Checklist save 3 recreated the aux 5 edit that had been lost, and this byte moved 0x1E -> 0x10 — exactly the value the original, supposedly unverifiable evidence recorded. So it moves for the AUX edit and for the LAMBDA edit (0x1E -> 0x00), which kills the 'it tracks the lambda configuration' reading I substituted when only the lambda pair was on disk. One byte responding to two unrelated configuration changes, with a different value each time, looks like a count or a packed field over the configured resources rather than a parameter of either. Still a candidate; what it is not, on the evidence of every other diff, is a global checksum.
- `0x06FD5` Unattributed - toggles 0x00 <-> 0x03: possibly UI or display state rather than calibration; low priority

## Coverage — the honest numbers

NAMED regions — the map's fields, tables and axes — account for **6855 of 73728 bytes (9.3%)**. Adding the schema's typed-but-unnamed records brings the structurally understood share to **43641 bytes (59.2%)**. The rest is the IO/comms region the checklist saves cover, record families the schema extraction window missed, and padding. Typed is not named: a schema record answers 'what shape and scale', a name still needs a screenshot or an edit.
