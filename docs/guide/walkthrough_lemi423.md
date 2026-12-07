# Walk-through: LEMI-423

What differs for a LEMI-423 with LEMI-120 coils. Follow the [shared page](walkthrough.md) and
read the matching step here. Walked on 3 Dec 2026 with Curnamona Cube 2021, D02 (local, 42 h)
against E08 (remote, 96 h, 148.6 km away), 1000 Hz, and again on 7 Dec 2026 on this version's
libraries, with the same texts, windows, mask and quadrants; the shots of the shared page are
this walk.
The same steps apply to the Kalkaroo LEMI-423 sites of the NCI collection,
https://doi.org/10.25914/8cwh-7t72.

## The site folder ([step 2](walkthrough.md#2-the-field-data-on-the-drive))

```
data folder/
  D02/   1624949744.B423  1624955148.B423  ...   (one file per 90 min)
  E08/   ...
```

1. One folder per site of `<unix time>.B423` files, straight from the logger's card.
2. A gap between files starts a new run (D02 made 2 runs, E08 3).
3. The files carry the logger's serial, firmware, GPS position, elevation and rate.

## New survey ([step 3](walkthrough.md#3-new-survey))

| Field | Value used | Note |
|---|---|---|
| Instrument | `lemi423` | "auto (from the files)" finds it too |
| channels recorded | `Ex Ey Bx By` | the default; Bz only where a third coil was laid |
| Time zone (IANA) | `Australia/Adelaide` | |
| Usual dipole length (m) | 50.00 | the length most sites had |
| Usual azimuths Ex, Ey | 0.00, 90.00 | |
| Electric gain (EDL), Logger clock zone (Orange Box) | empty | not used by a LEMI-423 |

1. New survey took 6-7 s for one site; the map job after it took 1-3 min (it depends on the
   internet).
2. The console line "coil response copied: sensors/l120n.rsp (the Burra LEMI-120 table): check it
   is this survey's coils" is expected (next section).

What New survey writes into `defaults:` and `processing:` of `survey.yaml`:

| Key | Value | Meaning |
|---|---|---|
| `calibration_fn` | `sensors/l120n.rsp` | the LEMI-120 coil response |
| `h_scale` | `-1000.0` | pT to nT and the coils' sign |
| `flip_reversed_dipoles` | `true` | a line with azimuth 180 or 270 is sign-flipped at ingest |
| `sample_rate` | `1000` | from the files |
| `notch_frequencies` | `[50.0, 150.0]` | bands kept clear of the mains lines |

## Calibration file

1. New survey copies the LEMI-120 table `l120n.rsp` from `surveys/burra/sensors/` into the
   survey's `sensors/` folder.
2. For other coils give their table: `python scripts/new_survey.py ... --calibration FILE`.
3. Without a coil response only a warning is logged and the impedance is wrong.
4. This table has one bad point at 0.1325 Hz, about +3 deg in the phase at 7-9 s.

## The site table ([step 5](walkthrough.md#5-the-site-table-and-editing-metadata))

1. D02's Ex was laid south: `azimuth_ex` 180 in the table. Ingest flips it ("D02 ex: azimuth
   180.0 -> sign-flipped to 0.0") and the xy phase sits in the first quadrant.
2. Position and elevation come from the logger's GPS and are kept over the table's (E08: 61.3 m
   kept, 86 m in the table); the status line says so in red.
3. Declination is filled at New survey from the GPS position, so Check gives no WARN for it.

![Import site table: 2 of 2 sites matched](figures/walkthrough/lemi423/06_import_site_table.png)

1. Import site table...
2. The status line: sites matched, and positions kept.
3. Remote E08, from the table.

## Build MTH5 ([step 7](walkthrough.md#7-build-mth5))

| Site | Files | Runs | Raw | Archive | Time |
|---|---|---|---|---|---|
| D02 | 28 | 2 | 4.2 GB | 2.38 GB | 30 s |
| E08 | 64 | 3 | 9.6 GB | 5.48 GB | 66-72 s |

1. Plan for an archive about half the size of the B423 files.
2. Each ingest logs "Filter type is set to frequency response table, but should be fap": harmless.
3. The tree then lists windows of 2.0 h.

## What to look for ([steps 8-12](walkthrough.md#8-time-series))

1. Spectra: Schumann peaks at 8, 14 and 20 Hz; one narrow 50 Hz line and a small one at 150 Hz.
2. Coherence of D02 with E08: By-Ex 0.8-0.9, Bx-Ey 0.4-0.7, By-rBy about 0.9.
3. Filter Data: no filter was needed. The two mains lines are kept out of the bands by
   `notch_frequencies`; declare a filter only for broad noise or many lines.
4. Before ingest, two LEMI-423 checks read the B423 files:
   `python scripts/timing_qc.py <survey.yaml> D02 E08` (the clocks) and
   `python scripts/noise_psd.py <survey.yaml> D02` (a first look at the noise).

## Cross-powers and Process ([steps 13-14](walkthrough.md#13-cross-powers-and-masks))

1. Window "whole overlap 2021-06-29 06:55 to 2021-07-01 00:11 UTC (41.3 h)"; Compute took 17-28 s.
2. One mask at band 28.96 s over 16:15-17:25 UTC, "all bands" unticked.
3. Process of the 41.3 h overlap at 1000 Hz took 2.6-3.0 min: 60 periods, 0.0056 s to 4472 s.

## The quadrant check ([step 15](walkthrough.md#15-view-edis-and-the-phase-quadrant-check))

At 10-100 s: xy +32 deg (10 of 10 periods in the first quadrant), yx -128 deg (10 of 10 in the
third). The run's own line: "D02: median phases 0.1-10 s xy +40 deg, yx -132 deg (physical
quadrants)". An xy phase in the third quadrant usually means a line laid south or west with
azimuth 0 or 90 in the table.

## Traps

- Data folder set to one site folder instead of the folder holding them.
- A south or west line left at azimuth 0 or 90: the flip is applied only when the azimuth says
  180 or 270.
- The coil table of another coil set not given: the Burra LEMI-120 table is copied by default.
- The table imported before Add sites: rows of folders with no entry are left alone.
- After Add sites the map shows only the first site: run `python scripts/fetch_basemap.py
  surveys/<name>/survey.yaml`.
- The figure is named `..._vs_lemimt.png` even with no reference EDI; it holds the run alone.
