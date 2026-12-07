# Walk-through: Earth Data PR6-24 (EDL)

What differs for an EDL PR6-24 long-period site with Bartington fluxgates. Follow the
[shared page](walkthrough.md) and read the matching step here. Walked on 3 Dec 2026 with
Queensland AusLAMP Phase 2, Q69N (local) against Q68N (remote, 105.4 km away), 10 Hz,
about 65 days each. On 7 Dec 2026 this version's libraries built the same Q69N archive as the
earlier ones, sample for sample, and the run gave the same quadrant line; the other numbers are
from 3 Dec.

## The site folder ([step 2](walkthrough.md#2-the-field-data-on-the-drive))

```
data folder/
  Q69N/
    config/recorder.ini   log/   temp/
    203/  Q69N_060722025759.BX  .BY  .BZ  .EX  .EY  (+ .gps .gst .pll, one file a channel an hour)
    204/  ...
    268/
  Q68N/ ...
```

1. Day-of-year folders hold one file per channel per hour: about 7900 files a site for 65 days.
2. The files carry no position: it comes from the field sheet ([step 5](#the-site-table)).
3. The dates read 2006 for 2026 (the PR6-24 GPS week rollover). Both sites carry the same
   shift, so a pair still overlaps; do not change the dates.

## New survey ([step 3](walkthrough.md#3-new-survey))

| Field | Value used | Note |
|---|---|---|
| Instrument | `edl` | choose it: with "auto (from the files)" the channel presets stay empty |
| channels recorded | `Ex Ey Bx By Bz` | |
| Time zone (IANA) | `Australia/Brisbane` | |
| Usual dipole length (m), Usual azimuths | 50.00; 0.00, 90.00 | the real ones come with the site table |
| Electric gain (EDL) | empty | see below |

![New survey for an EDL site](figures/walkthrough/edl/02_new_survey_dialog.png)

1. Data folder.
2. Workspace folder.
3. Survey name.
4. Instrument.
5. Time zone (IANA).
6. Usual dipole length (m).
7. Usual azimuths Ex, Ey (deg from magnetic north).
8. Electric gain (EDL): left empty.
9. Where `survey.yaml` is written.
10. OK.

1. The console says "EDL files carry no position: set it from the field sheet" and the map job
   stops at once ("no site in the survey declares a latitude and a longitude"). Both are
   expected; the map is fetched after the first Save with positions.
2. Electric gain (EDL): leave it empty. The reader already applies the x10 terminal box. Type a
   gain only when the field notes give one beyond that box. The field's own hint
   ("e.g. 10 for the x10 terminal box") is wrong for these sites: a gain of 10 typed here
   makes the apparent resistivity 100 times too large.

What New survey writes:

| Key | Value | Meaning |
|---|---|---|
| `instrument` | `edl` | |
| `sample_rate` | `10` | from the files |
| `sensor_type` | `bartington` | from the 10 Hz rate (`lemi120` for coils at 500 or 1000 Hz) |
| `flip_reversed_dipoles` | `true` | a line at azimuth 180 or 270 is sign-flipped at ingest |
| `min_period`, `max_period` | 0.2 s (2 / rate), 100000 s | no notch |
| `calibration_fn`, `h_scale` | `sensors/l120n.rsp`, `-1000.0` | LEMI-120 items, not used with `sensor_type: bartington` |

No calibration file is needed for fluxgates (142.857 uV/nT in the reader).

## The site table

([Step 5](walkthrough.md#5-the-site-table-and-editing-metadata).) Fill latitude, longitude,
elevation, both dipole lengths and azimuths from the field sheet.

1. An Ey laid to the west is `azimuth_ey` 270 (Q69N), not 90.
2. The first Save with positions starts the map download (1.5 min here, internet needed).
   Build MTH5 is greyed ("a job is running - wait for it to finish") until the console strip
   reads "--- fetch_basemap (needs internet): done".

## Check ([step 6](walkthrough.md#6-check))

Check gives a WARN `no_declination` at each site. Fill the declinations from the positions,
then press Check again:

Command line: `python scripts/declination.py surveys/<name>/survey.yaml --write`

![Check: 0 STOP and 2 WARN](figures/walkthrough/edl/08_check.png)

1. Check.
2. The summary: STOP and WARN counts.
3. A finding: double-click selects its site.

## Build MTH5 ([step 7](walkthrough.md#7-build-mth5))

| Site | Files | Runs | Archive | Time |
|---|---|---|---|---|
| Q69N | 7905 | 1 | 2.27 GB | 2.3 min |
| Q68N | 7900 | 2 | 2.27 GB | 4.1 min |

1. The tree lists windows of 24 h (66 for Q69N).
2. Warnings "... at the rail, saturated?" (1-3 % of the samples here) are reported, not fatal.
   At these sites they mark slow drift, not clipping (no sample sits at a limit): look at the
   record before leaving anything out.
3. The tooltip and log speak of "B423 files" and "LEMI-423 runs": the EDL reader runs all the same.
4. A site built from the command line stays grey in the tree until the survey is opened again.

## What to look for ([steps 8-12](walkthrough.md#8-time-series))

1. Five channels, Bx By Bz (nT) and Ex Ey (mV/km). A window title such as "02:57:59 to 02:57:59
   UTC (24.00 h ...)" is a whole day, not zero length.
2. Spectra: a line near 1 Hz in Bx (the fluxgate line) and a flat electric floor above 0.2 Hz.
3. Spectrogram: short magnetic transients.
4. Coherence with Q68N at 100-1000 s: 0.4-0.9.
5. Filter Data: no filter is needed when the band of interest is above 10 s.

## Cross-powers and Process ([steps 13-14](walkthrough.md#13-cross-powers-and-masks))

1. Window "whole overlap 2006-07-22 02:57 to 2006-09-25 17:44 UTC (1574.8 h)"; Compute took
   78 s for 9449 chunks of 10 min.
2. At band 289.6 s the chunks are 7.3 h long: dragging over 19 low-coherence chunks gave
   17 masks over 139 h of that band only ("all bands" unticked).
3. Process: Min period 0.2000 s, Max period 100000.0 s as the survey gives; 2.1 min.
   54 periods, 0.45 s to 89,400 s.

## The quadrant check ([step 15](walkthrough.md#15-view-edis-and-the-phase-quadrant-check))

At 100-1000 s: xy +26 to +56 deg (first quadrant), yx -163 to -137 deg (third), 10 of 10 periods.
The run's own line: "median phases 30-3000 s xy +46 deg, yx -151 deg (physical quadrants)".
Below about 2 s the electric noise floor scatters both phases, and above about 10,000 s too few
windows do; neither touches 100-1000 s.

![Q69N rr Q68N, phase -180 to 180 deg](figures/walkthrough/edl/24_view_edis.png)

1. The EDI, ticked: Q69N rr Q68N.
2. rho and phase.
3. -180 to 180 deg.
4. Phase: xy between 0 and 90 deg, yx between -180 and -90 deg.

## Traps

- Electric gain typed as 10 for the x10 box: the gain is applied twice.
- Positions not entered: no declination, no map.
- Ey to the west entered as 90.
- The 2006 dates "fixed" by hand.
- Instrument left on "auto (from the files)": the channel presets stay empty.
