# Walk-through: Phoenix MTU-5C and MTU-8A

What differs for Phoenix receivers. Follow the [shared page](walkthrough.md) and read the
matching step here. Walked on 3 Dec 2026 with Kalkaroo E7_repeat (MTU-5C, receiver 10240,
18.3 h, local) against RR_201201 (MTU-8A, receiver 10139, magnetics only, 137 h, remote,
15.4 km away), both at 150 Hz, and again on 7 Dec 2026 on an install of this version, with
their 24 kHz bursts. Data: the Kalkaroo raw time series,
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
4. The `.td_150` files (150 Hz, continuous) are read into the site. The `.td_24k` files (2 s
   bursts every 30 s at 24 kHz) go to a burst site that New survey writes
   ([The 24 kHz bursts](#the-24-khz-bursts)).

## New survey ([step 3](walkthrough.md#3-new-survey))

| Field | Value used | Note |
|---|---|---|
| Instrument | `phoenix` | channels recorded becomes `E and H`; Usual dipole length is greyed |
| Time zone (IANA) | `Australia/Adelaide` | |
| Usual azimuths Ex, Ey | 0.00, 90.00 | |
| Electric gain (EDL), Logger clock zone, Site table | empty | |

1. New survey reads every file header, bursts included: 1.5-3 min here for one recording. Wait
   for the console line "wrote ... 1 sites, sample_rate 150 Hz", then "added 1 burst site(s):
   E7_repeatH (bursts_of E7_repeat, 24000 Hz)".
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

1. Add sites asks "Add 1 site(s) that have a folder and no entry: RR_201201 and 1 burst site(s):
   RR_201201H? Nothing else in the file changes." The console then warns "RR_201201: declared
   channel(s) ex ey not among the first file's columns (hx hy)". Check does not repeat it.
2. Double-click RR_201201's `channels` cell and pick `H only` (the choices: `E and H`,
   `E and H, Hz`, `H only`, `custom...`); press "Save survey.yaml" ("Saved 1 change at 1 site.").
   RR_201201H follows it.
3. Site table: leave latitude, longitude, elevation and the dipole lengths empty (they come
   from the files); fill `azimuth_ex`, `azimuth_ey` and `remote`.
4. Coil serials come from the metadata file. To set them by hand (no column on Metadata):

Command line: `python scripts/survey_set.py surveys/<name>/survey.yaml E7_repeat coil_hx=54870 coil_hy=54872`

![RR_201201 set to H only](figures/walkthrough/phoenix/06_edit_and_save.png)

1. RR_201201 channels: H only (double-click, pick).
2. Save survey.yaml.
3. The status line after Save.
4. E7_repeatH, RR_201201H: the burst sites written by New survey and Add sites.

## Build MTH5 ([step 7](walkthrough.md#7-build-mth5))

| Site | Receiver | Files | Runs | Archive | Time |
|---|---|---|---|---|---|
| E7_repeat | MTU-5C (RMT03-D) | 732 | 1 | 158 MB | 7-19 s |
| RR_201201 | MTU-8A (RMT05) | 2736 | 1 | 591 MB | 14-62 s |

1. Stamps of file version 2 are 1 s behind GPS: 1.0 s is added and noted in the run.
2. The 150 Hz stream is 0.1148 s behind the bursts. It cancels in a Phoenix-Phoenix pair; when
   a Phoenix site is paired with another recorder, declare `clock_offset_s: -0.1148`.
3. The tooltip and log speak of "B423 files" and "LEMI-423 runs": the Phoenix reader runs all
   the same.
4. Leave E7_repeatH and RR_201201H for now ([The 24 kHz bursts](#the-24-khz-bursts)).

## What to look for ([steps 8-12](walkthrough.md#8-time-series))

1. Windows of 13.3 h and 4.9 h. The coils start with a spike of about -200 nT in the first
   seconds; the electrodes drift for hours while they settle.
2. Spectra: Schumann peaks at 8, 14 and 20 Hz and a narrow 50 Hz line on By and Ex.
3. Coherence with RR_201201: Bx-rBx and By-rBy 0.8-0.95.
4. Filter Data: "Add" > "50 Hz + harmonics" (mains 50, harmonics 9, q 30, passes 2) removed the
   line; "Save filters.yaml". The run builds a filtered copy first (2 s here). "Copy to
   sites..." marks the burst sites "(burst site)" and "Select all" leaves them out: a burst
   site's filters are set on its own window ([The 24 kHz bursts](#the-24-khz-bursts)).

## Cross-powers and Process ([steps 13-14](walkthrough.md#13-cross-powers-and-masks))

1. Window "whole overlap 2020-12-06 03:56 to 2020-12-06 22:13 UTC (18.3 h)"; Compute took 2-3 s.
2. The first chunk (the coils' start) stands apart on every panel: it was masked with
   "all bands" ticked, a time cut.
3. Add to queue shows `--min-period 0.0269` in the Options column although nothing was
   changed: the box rounds the survey's value. The impedance is not harmed, but the bands no
   longer fall on the bursts' edges. To keep them, run from the command line.
4. The run took 23-28 s: 48 periods, 0.030 s to 1571 s.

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

## The 24 kHz bursts

The bursts give periods from 0.00019 s to 0.15 s, well below the 150 Hz EDI's 0.030 s.
E7_repeat's 18.3 h hold 2194 bursts. The bursts of a site are a site of their own, `<site>H`,
processed against the remote's bursts.

**Declare.** New survey and Add sites write each burst site after its site (number 4 in the
figure of Add sites above):

```
  E7_repeatH:
    bursts_of: E7_repeat
    sample_rate: 24000.0
```

A burst site takes its site's position, channels and timing, but none of its filters or masks.
For a survey made before this version, press Add sites ("Add 2 burst site(s): E7_repeatH,
RR_201201H? ...").

**Build.** On Time Series select E7_repeatH and press "Build MTH5". It writes the raw archive of
the whole deployment, one run per burst: 2194 runs, 1.8 GB, 1.4 min. No filtered
copy follows. Process lists E7_repeatH as soon as it is built. The remote's burst site needs
its archive too, and RR_201201H's 137 h of bursts make over 6 GB: build only the pair's first
2 h (times in UTC; 240 bursts, 0.1 GB, 10 s).

Command line: `python scripts/ingest_site.py surveys/<name>/survey.yaml RR_201201H --start 2020-12-06T03:56 --end 2020-12-06T05:56`

**Look.** Open E7_repeatH in the Sites tree (37 windows of 0.5 h) and click a window: the bursts
are drawn where they are, nothing between them. Spectra draws the mean of the bursts' own
spectra. Spectrogram draws one column per burst; its Window and Step boxes do nothing there.
Coherence draws no panels on a burst window and says why in one line ("E7_repeatH is a burst
site: its window is mostly gap, so no band coherence is drawn. ..."): look at it on E7_repeat.

![E7_repeatH on Time Series](figures/walkthrough/phoenix/30_bursts_timeseries.png)

1. E7_repeatH: the burst site, its 0.5 h windows below it.
2. A window: 2020-12-06 03:56 UTC (0.5 h).
3. The title: 24000 Hz, 60 gaps.
4. One burst: 2 s of 24 kHz data every 30 s (this one at 600 s).

![Spectra of the burst window](figures/walkthrough/phoenix/31_bursts_spectra.png)

1. The title: the mean of 60 bursts' own spectra.
2. Schumann peak near 8 Hz: natural signal.

**Filters.** A burst site's filters are its own; the walk saved none. Add them on Filter Data
with one of E7_repeatH's windows shown (the preview draws the bursts' own spectra) and press
"Save filters.yaml": it asks first ("... Save the filters under E7_repeatH?", No by default).
The first run that uses them builds a filtered copy of E7_repeatH's archive: COPY_VALUE min,
COPY_VALUE GB, about the size of the raw archive. E7_repeat's filters and masks still do not
apply to E7_repeatH.

**Process.** Choose Station to process "E7_repeatH  (bursts of E7_repeat, 24000 Hz)". The window
fills the rest: Remote reference RR_201201H (the bursts of E7_repeat's remote; the box offers
only sites at 24000 Hz), the 2 h the two share, and Min period 0.00016667 s (1/6000 s, the burst
site's own). Touch nothing else. The Run options line reads "E7_repeatH declares: none (raw
archive: a burst site takes none of E7_repeat's filters) | ...". The lamp reads "remote's bursts
cover the whole window to within one burst spacing (30 s; overlap 2.0 h)": the remote's last
burst ends seconds before the window does. Press Add to queue (Options "defaults"), then Run
queue.

![The burst pair queued](figures/walkthrough/phoenix/32_bursts_process.png)

1. Station to process: E7_repeatH  (bursts of E7_repeat, 24000 Hz).
2. Remote reference, preset: RR_201201H  (bursts of RR_201201, 24000 Hz).
3. Min period, filled by the window: 0.00016667 s.
4. The Run options line: no filters for either burst site.
5. Add to queue.
6. The queued job: defaults.

Command line: `python scripts/process_rr.py surveys/<name>/survey.yaml E7_repeatH RR_201201H "2020-12-06 03:56" "2020-12-06 05:56"`

**The EDI.** The run takes 5 min and writes `E7_repeatH_rr-RR_201201H_<yyyymmdd-hhmm>.edi`:
30 periods, 0.00019 s to 0.15 s. Its log gives "Extrapolating frequencies larger (11812.5 Hz)
than table frequencies (10240.0 Hz)." once, and at its end "... repeated 4799 more times": the
shortest band lies above the end of the coil table.
The quadrant line reads "not judged" (2 periods in 0.1-10 s). On View EDIs tick the burst EDI
and the 150 Hz EDI together: at the 7 periods both hold, 0.038-0.15 s, they agreed within
2.6 % in |Z| and 1.3 deg in phase.

![The burst EDI and the 150 Hz EDI](figures/walkthrough/phoenix/33_bursts_view_edis.png)

*xy on the left, yx on the right; the burst EDI blue (xy) and red (yx), the 150 Hz EDI teal
(xy) and orange (yx).*

1. The burst EDI, ticked: E7_repeatH rr RR_201201H.
2. The 150 Hz EDI, ticked: E7_repeat rr RR_201201.
3. Where the two meet: 0.038-0.15 s.

Cautions:

- A burst lasts 2 s, so the longest burst periods (0.1-0.15 s) rest on 13-20 cycles. On another
  Phoenix survey (3 Dec 2026, earlier libraries) the burst EDI missed the 150 Hz EDI at
  0.096-0.15 s by up to 1.1 decades in rho and 51 deg in phase in one mode per site, a miss made
  in the processing of the 2 s runs, not in the data. Use the burst curve only as far as it
  meets the 150 Hz EDI.
- E7_repeat's masks and filters do not reach E7_repeatH: the coils' start, masked on
  E7_repeat, lies in the burst window.
- The few shortest periods (0.3-0.6 ms) scatter, with large error bars.

## MTU-5C and MTU-8A side by side

| | MTU-5C | MTU-8A |
|---|---|---|
| Inputs at Kalkaroo | 0 Hy, 1 Ex, 2 Hx, 4 Ey (3 Hz, no coil) | 2 Hy, 3 Hx (E off); up to eight inputs |
| channels | `E and H` | `H only` when used as a magnetic remote |
| Dipole lengths | from the metadata file | none |
| Calibration, stamps, rate | as above | the same |
| 24 kHz bursts | burst site E7_repeatH | burst site RR_201201H, `H only` as its site |

## Traps

- The data folder set to the folder of recording folders.
- The calibration files left out.
- An MTU-8A remote left on `E and H`.
- A copy without `empower_recmeta.json`: wrong coil serials, no warning.
- `--min-period 0.0269` added by the Process tab to the 150 Hz pair (not to the burst pair).
- Build MTH5 pressed on RR_201201H: the whole 137 h of bursts, over 6 GB. A stopped build
  leaves its part-built archive under the archive's name.
