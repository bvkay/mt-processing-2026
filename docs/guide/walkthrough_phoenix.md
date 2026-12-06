# Walk-through: Phoenix MTU-5C and MTU-8A

What differs for Phoenix receivers. Follow the [shared page](walkthrough.md) and read the
matching step here. Walked on 3 Dec 2026 with Kalkaroo E7_repeat (MTU-5C, receiver 10240,
18.3 h, local) against RR_201201 (MTU-8A, receiver 10139, magnetics only, 137 h, remote,
15.4 km away), both at 150 Hz. Data: the Kalkaroo raw time series,
https://doi.org/10.25914/8cwh-7t72.

## The site folder ([step 2](walkthrough.md#2-the-field-data-on-the-drive))

```
data folder/
  E7_repeat/                        <- a folder named as the site
    10240_2020-12-06-035623/        <- the recording folder as the receiver wrote it
      empower_recmeta.json  recmeta.json  config.json  ...
      0/  1/  2/  4/                <- one folder per input: .td_150 and .td_24k files
  RR_201201/
    10139_2020-12-01-060812/  ...  2/  3/
```

1. Make one folder per site, named as the site, and put its recording folder inside. Pointing
   the data folder at the recording folders themselves makes each recording a site named
   `10240_2020-12-06-035623`.
2. `empower_recmeta.json` (written by EMpower) is read first, else `recmeta.json`. Keep it: at
   E7_repeat the coil serials of `recmeta.json` are wrong and those of `empower_recmeta.json` right.
3. The input folders are numbered by the receiver's inputs; an input with no sensor has no
   folder (E7_repeat: no Hz coil, no `3/`).
4. The `.td_150` files (150 Hz, continuous) are read; the `.td_24k` bursts are left for a
   burst site ([instruments.md](instruments.md#phoenix-bursts)).

## New survey ([step 3](walkthrough.md#3-new-survey))

| Field | Value used | Note |
|---|---|---|
| Instrument | `phoenix` | channels recorded becomes `E and H`; Usual dipole length is greyed |
| Time zone (IANA) | `Australia/Adelaide` | |
| Usual azimuths Ex, Ey | 0.00, 90.00 | |
| Electric gain (EDL), Logger clock zone, Site table | empty | |

1. New survey reads every file header, bursts included: 163 s here for one recording. Wait for
   the console line "wrote ... 1 sites, sample_rate 150 Hz".
2. `dipole_length_ex` and `dipole_length_ey` of 0 take the lengths the receiver recorded.
   Type a taped length only where it differs.
3. `processing: min_period` is set to 0.026878... s so that the 150 Hz bands meet the bursts'.
4. New survey also copies `sensors/l120n.rsp` and writes `calibration_fn` and `h_scale: -1000.0`,
   with the line "check it is this survey's coils". These are LEMI-423 items: a Phoenix survey
   does not use them.

## Calibration files

1. Copy the receivers' `<receiver>_*.rxcal.json` and the coils' `<serial>_*.scal.json` into the
   survey's `sensors/` folder (`calibration_dir: sensors`). The walk used ten files: receivers
   10240 and 10139, coils 54870, 54872, 54042 and 54043.
2. They are not in the repository. For Kalkaroo they are in the raw collection's `Phoenix/`
   folder: `202011_Kalkaroo_Calibrations_Firmware-v1.54.2-0001002FX.zip` and
   `202104_Kalkaroo_Calibrations_Firmware-v1.54.2-0001002FX.zip`. Copy their `.rxcal.json` and
   `.scal.json` files.
3. Binary coil files (`.scal`) are converted with
   `python scripts/phoenix_cal_convert.py <folder or .zip> surveys/<name>/sensors`. A binary
   receiver file (`.rxcal`) is converted only beside an EMpower `.rxcal.json` of the same
   receiver, so keep the receivers' JSON files.
4. Of several dates the file dated to the recording is taken.
5. Without them ingest logs `no <serial>_*.scal.json in ...: no coil response` and the impedance
   is wrong.

## Add sites and the channels of an MTU-8A remote ([steps 4-5](walkthrough.md#4-add-sites))

1. After Add sites the console warns "RR_201201: declared channel(s) ex ey not among the first
   file's columns (hx hy)". Check does not repeat it.
2. Double-click RR_201201's `channels` cell and pick `H only` (the choices: `E and H`,
   `E and H, Hz`, `H only`, `custom...`); press "Save survey.yaml" ("Saved 1 change at 1 site.").
3. Site table: leave latitude, longitude, elevation and the dipole lengths empty (they come
   from the files); fill `azimuth_ex`, `azimuth_ey` and `remote`.
4. Coil serials come from the metadata file. To set them by hand (no column on Metadata):

Command line: `python scripts/survey_set.py surveys/<name>/survey.yaml E7_repeat coil_hx=54870 coil_hy=54872`

![RR_201201 set to H only](figures/walkthrough/phoenix/06_edit_and_save.png)

1. RR_201201 channels: H only (double-click, pick).
2. Save survey.yaml.
3. The status line after Save.

## Build MTH5 ([step 7](walkthrough.md#7-build-mth5))

| Site | Receiver | Files | Runs | Archive | Time |
|---|---|---|---|---|---|
| E7_repeat | MTU-5C (RMT03-D) | 732 | 1 | 151 MB | 19 s |
| RR_201201 | MTU-8A (RMT05) | 2736 | 1 | 564 MB | 62 s |

1. Stamps of file version 2 are 1 s behind GPS: 1.0 s is added and noted in the run.
2. The 150 Hz stream is 0.1148 s behind the bursts. It cancels in a Phoenix-Phoenix pair; when
   a Phoenix site is paired with another recorder, declare `clock_offset_s: -0.1148`.
3. The tooltip and log speak of "B423 files" and "LEMI-423 runs": the Phoenix reader runs all
   the same.

## What to look for ([steps 8-12](walkthrough.md#8-time-series))

1. Windows of 13.3 h and 4.9 h. The coils start with a spike of about -200 nT in the first
   seconds; the electrodes drift for hours while they settle.
2. Spectra: Schumann peaks at 8, 14 and 20 Hz and a narrow 50 Hz line on By and Ex.
3. Coherence with RR_201201: Bx-rBx and By-rBy 0.8-0.95.
4. Filter Data: "Add" > "50 Hz + harmonics" (mains 50, harmonics 9, q 30, passes 2) removed the
   line; "Save filters.yaml". The run builds a filtered copy first (2 s here).

## Cross-powers and Process ([steps 13-14](walkthrough.md#13-cross-powers-and-masks))

1. Window "whole overlap 2020-12-06 03:56 to 2020-12-06 22:13 UTC (18.3 h)"; Compute took 3 s.
2. The first chunk (the coils' start) stands apart on every panel: it was masked with
   "all bands" ticked, a time cut.
3. Add to queue shows `--min-period 0.0269` in the Options column although nothing was
   changed: the box rounds the survey's value. The impedance is not harmed, but the bands no
   longer fall on the bursts' edges. To keep them, run from the command line.
4. The run took 28 s: 48 periods, 0.030 s to 1571 s.

![Queued with --min-period 0.0269](figures/walkthrough/phoenix/22_process_queued.png)

1. MT impedance and tipper.
2. Station to process: E7_repeat.
3. Remote reference: RR_201201.
4. Window start (UTC), filled with the overlap.
5. Add to queue.
6. Run queue.
7. The queued job: `--min-period 0.0269`.

Command line: `python scripts/process_rr.py surveys/<name>/survey.yaml E7_repeat RR_201201 "2020-12-06 03:56" "2020-12-06 22:13"`

## The quadrant check ([step 15](walkthrough.md#15-view-edis-and-the-phase-quadrant-check))

At 10-100 s: xy +70 to +88 deg (first quadrant), yx -131 to -122 deg (third), 10 of 10 periods.
The run's own line: "median phases 0.1-10 s xy +20 deg, yx -144 deg (physical quadrants)".

![E7_repeat rr RR_201201, phase -180 to 180 deg](figures/walkthrough/phoenix/26_view_edis_phase_unfolded.png)

1. The EDI, ticked: E7_repeat rr RR_201201.
2. rho and phase.
3. -180 to 180 deg.
4. Phase: xy between 0 and 90 deg, yx between -180 and -90 deg.

## MTU-5C and MTU-8A side by side

| | MTU-5C | MTU-8A |
|---|---|---|
| Inputs at Kalkaroo | 0 Hy, 1 Ex, 2 Hx, 4 Ey (3 Hz, no coil) | 2 Hy, 3 Hx (E off); up to eight inputs |
| channels | `E and H` | `H only` when used as a magnetic remote |
| Dipole lengths | from the metadata file | none |
| Calibration, stamps, rate | as above | the same |

## Traps

- The data folder set to the folder of recording folders.
- The calibration files left out.
- An MTU-8A remote left on `E and H`.
- A copy without `empower_recmeta.json`: wrong coil serials, no warning.
- `--min-period 0.0269` added by the Process tab.
