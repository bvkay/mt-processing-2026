# Walk-through: from field data to an EDI

This page is the path every recorder takes, with the window open beside it: install, the
field data, a new survey, the archives, a look at the data, filters and masks, a
remote-reference run and the phase check. What differs for one recorder is on its own page:

- [LEMI-423](walkthrough_lemi423.md) (shots on this page: Curnamona Cube D02 with remote E08;
  the zoom and filter shots: Curnamona Cube M03, a site with strong mains hum)
- [Earth Data PR6-24](walkthrough_edl.md) (Queensland AusLAMP Q69N with remote Q68N)
- [Phoenix MTU-5C and MTU-8A](walkthrough_phoenix.md) (Kalkaroo E7_repeat with remote RR_201201,
  and their 24 kHz bursts)

Example data: the Kalkaroo MT survey (NCI), collection <https://doi.org/10.25914/thq3-r534>;
its raw time series (MTU-8A, MTU-5C, LEMI-423) <https://doi.org/10.25914/8cwh-7t72>.
Every step was walked on 3 Dec 2026 on an install made from GitHub as below, and the Phoenix
route, its bursts included, again on 7 Dec 2026 on an install of this version. The shots show
the folder paths of the machine they were taken on; yours differ. The numbers in a shot are
listed under it.

## 0 Read first

- [What remote-reference MT processing does](remote_reference.md): the ideas behind every step.
- [Run options](run_options.md): what each processing setting does, and what no setting fixes.

## 1 Install

| You need | Notes |
|---|---|
| Miniconda (or Anaconda) | gives `conda` and the "Anaconda Prompt" |
| Git for Windows | pip fetches five MT libraries from GitHub with it |
| Internet | for the install, and for the site map tiles later |
| About 2 GB free on C: | the environment; a survey's archives need more where its workspace is |

1. Install Miniconda for Windows (docs.anaconda.com/miniconda), all options as offered.
2. Install Git for Windows (git-scm.com) and keep "Git from the command line and also from
   3rd-party software".
3. Open "Anaconda Prompt" from the Start menu, go to the folder that will hold the code and type:
   ```
   git clone https://github.com/bvkay/mt-processing-2026
   cd mt-processing-2026
   ```
4. Make the environment (it is named `bbmt-2026`; several minutes, more on a first install):
   ```
   conda env create -f environment.yml
   conda activate bbmt-2026
   ```
   Type `conda activate bbmt-2026` in every new prompt, and start from the
   `mt-processing-2026` folder: the scripts are run as `python scripts/...`.
5. Check it: `python -m mt_workbench --help` prints `usage: python -m mt_workbench [-h] [--stacks] [survey_yaml]`,
   and `python tests/survey_unit.py` ends with `PASS  survey_unit (17 tests)`.
6. Open the window: `python -m mt_workbench`. It shows ten tabs, Metadata to View tensors,
   and the status line "no survey loaded - File > Open survey...".

![The window with no survey](figures/walkthrough/lemi423/01_window_no_survey.png)

1. The ten tabs, Metadata to View tensors.
2. Open survey.yaml...: opens a survey made before.
3. New survey...: makes a survey from a data folder (step 3).

A longer check (1.5 min) makes a survey and builds archives from small made-up files:
`set QT_QPA_PLATFORM=offscreen`, then `python tests/gui_new_survey_flow_unit.py`, which ends
`PASS  gui_new_survey_flow_unit (0 of 166 checks failed)`. Close that prompt afterwards: with the setting left on, the
window does not show. Do not use `tests/gui_smoke.py` as a check: it needs survey archives a
clone does not have and stops at its first check.

What the GitHub copy does not hold:

- the Phoenix calibration files (`*.rxcal.json`, `*.scal.json`): with the instruments, or in
  the data collection ([Phoenix page](walkthrough_phoenix.md#calibration-files));
- the example surveys `MT_Kalkaroo` and `qld_phase2_gate`: make your own with New survey;
- MANTLE: the engine `mantle` is greyed out on the Process tab; aurora does every run.

## 2 The field data on the drive

1. Put one folder per site, named as the site, inside one data folder. That data folder is
   what New survey asks for.
2. A second deployment of a station goes in a folder of its own, such as `SA106_2`.
3. Leave the data where they are: the window reads them in place. It writes archives and EDIs
   into the workspace folder (by default `work` inside the data folder).

| Recorder | Inside a site folder |
|---|---|
| LEMI-423 | `<unix time>.B423` files, one per 90 min |
| EDL PR6-24 | day-of-year folders (`203`, `204`, ...) of hourly `.BX` `.BY` `.BZ` `.EX` `.EY` files, plus `config/recorder.ini` |
| Phoenix MTU-5C, MTU-8A | the receiver's recording folder `<receiver>_<yyyy-mm-dd-hhmmss>` with `recmeta.json` and one numbered folder per input |

## 3 New survey

1. Metadata tab: press "New survey...".
2. Data folder: the folder that holds the site folders (not one site folder). Workspace folder:
   where archives and EDIs go; it fills as `<data folder>\work`.
3. Survey name: 30 characters at most, letters, digits, `_` and `-`.
4. Instrument and channels recorded, Time zone (IANA), Usual dipole length (m), Usual azimuths
   Ex, Ey (deg from magnetic north): from the field sheet ([per recorder](#per-recorder)).
5. Leave Electric gain (EDL) and Logger clock zone (Orange Box) empty unless your recorder's
   page says otherwise. The line above OK shows where `survey.yaml` will be written:
   `surveys\<name>\survey.yaml` inside the `mt-processing-2026` folder.
6. Press OK. The survey opens with one row per site; the console strip at the bottom shows
   what was read. A map job ("fetch_basemap (needs internet)") follows and can take minutes.
7. Phoenix: New survey also writes a burst site `<site>H` for each site folder with 24 kHz burst
   files ([Phoenix page](walkthrough_phoenix.md#the-24-khz-bursts)).

![The New survey dialog](figures/walkthrough/lemi423/02_new_survey_dialog.png)

1. Data folder.
2. Workspace folder.
3. Survey name.
4. Instrument.
5. Time zone (IANA).
6. Usual dipole length (m).
7. Usual azimuths Ex, Ey (deg from magnetic north).
8. Where `survey.yaml` is written.
9. OK.

Command line: `python scripts/new_survey.py <data folder> --name NAME --instrument lemi423 --timezone Australia/Adelaide --workspace <workspace>`

## 4 Add sites

1. Put the new site folder in the data folder.
2. Press "Add sites" and answer Yes to "Add 1 site(s) that have a folder and no entry: ...".
   Nothing else in the file changes.
3. Save any edits of the table before Add sites.
4. Phoenix: the question also names the burst sites it writes ("... and 1 burst site(s):
   RR_201201H?").

The site map is made once, at New survey. After Add sites it shows only the first sites:
run `python scripts/fetch_basemap.py surveys/<name>/survey.yaml` to cover them all.

Command line: `python scripts/new_survey.py <data folder> --name NAME --out surveys/NAME/survey.yaml`

## 5 The site table and editing metadata

1. Make a CSV of the field sheet from `docs/guide/site_table_template.csv`, or with this
   header (one row per site; an empty cell leaves a value alone):
   ```
   site,latitude,longitude,elevation,dipole_length_ex,dipole_length_ey,azimuth_ex,azimuth_ey,remote,timing,notes
   ```
2. Press "Import site table..." and pick it. The status line says how many sites matched and
   which positions were kept (a position read from the recorder is kept over the table's).
3. A line laid south or west takes azimuth 180 or 270; ingest flips its sign.
4. Double-click a cell to edit it. The `remote` column names each site's remote.
5. Press "Save survey.yaml". Until then nothing is written; the old file is kept as
   `survey.yaml.previous`.

![The site table after Save](figures/walkthrough/lemi423/07_edit_save.png)

1. Save survey.yaml: writes the table.
2. The status line after Save.
3. The cell edited (double-click to edit).

## 6 Check

1. Press "Check". STOP rows (red) stop an ingest; WARN rows (yellow) are to be read first.
2. Double-click a row to select its site. "0 STOP and 0 WARN ... ready for ingest" means go on.
3. Phoenix: WARN `burst_site_missing` means a site's burst files have no burst site: press
   Add sites.

Command line: `python scripts/check_survey.py surveys/NAME/survey.yaml`

## 7 Build MTH5

1. Time Series tab: select a site in the Sites tree ("no MTH5 yet - select the site and press
   Build MTH5") and press "Build MTH5".
2. Watch the hint line (`building <site>.h5 ...`) and the console strip; the tree row does not
   change until it is done. Then build the remote the same way.
3. When done the tree lists the site's windows (`2021-06-29 18:55 UTC (2.0 h)`, ...). The archive
   is `<workspace>\mth5\<site>.h5`.
4. Phoenix: a burst site lists windows of 0.5 h, 60 bursts each. Build MTH5 builds a site's whole
   deployment: build the remote's bursts for a few hours from the command line
   ([Phoenix page](walkthrough_phoenix.md#the-24-khz-bursts)).

![Two archives built](figures/walkthrough/lemi423/11_timeseries_archives_built.png)

1. Site D02: its archive's windows below it.
2. A window: `2021-06-29 18:55 UTC (2.0 h)`.
3. Site E08, the remote.
4. Build MTH5 (greyed: the archive exists).

Command line: `python scripts/ingest_site.py surveys/NAME/survey.yaml SITE` (or `--all`)

## Look at the data (steps 8-11)

Phoenix: a window of a burst site draws its 2 s bursts and their mean spectrum
([Phoenix page](walkthrough_phoenix.md#the-24-khz-bursts)).

### 8 Time Series

1. Click a window in the tree. Every channel is drawn at the full rate, Bx By (nT) above Ex Ey
   (mV/km); the title gives the times in UTC, the rate and the samples per channel.
2. Zoom and move with the mouse (numbers 2 below); the y axes follow the data in view.
   "Use visible range as processing window" sends the range in view to Process.

![A 2 h window of M03](figures/walkthrough/lemi423/12_timeseries_window.png)

1. The window clicked: `2021-08-18 22:28 UTC (2.0 h)`.
2. Wheel over a plot: zoom in time; drag: move along time.
3. Use visible range as processing window.

![The same record, 10 s](figures/walkthrough/lemi423/12b_timeseries_10s.png)

1. View All: back to the whole window.
2. X axis: type a time range.

What to look for, zoomed in:

![Mains hum at 0.2 s](figures/walkthrough/lemi423/12c_timeseries_02s.png)

*Mains hum: ten cycles in 0.2 s, a 50 Hz ripple on every channel (M03).*

1. One cycle of the ripple: 0.02 s, so 50 Hz.

![A spike at the start](figures/walkthrough/phoenix/12d_spike_start.png)

*A spike: the coils settling in the first minutes of Kalkaroo E7_repeat.*

1. Bx at -202 nT, 53 s after the start.
2. By at -200 nT.

![Electrode drift](figures/walkthrough/phoenix/12e_drift_electric.png)

*Drift: the electric levels wander by 110-140 mV/km over 13.3 h as the electrodes settle (E7_repeat).*

1. Ex: the level wanders 111 mV/km.
2. Ey: the level wanders 142 mV/km.

A saturated or dead channel is not shown: none of the example records has one.

### 9 Spectra

1. Open the Spectra tab: By with Ex (Zxy) and Bx with Ey (Zyx) for the loaded window, the
   remote's coil in grey once a remote is chosen on Coherence.
2. Signal: the Schumann peaks near 8, 14 and 20 Hz. Noise: narrow lines (50 Hz and its
   harmonics are marked) and broad humps above the natural level.

![Spectra of D02 with E08](figures/walkthrough/lemi423/13_spectra.png)

1. Schumann peak near 8 Hz: natural signal.
2. 50 Hz line (mains).
3. The remote's coil (`rBy E08  (nT)²/Hz, scalar gain`), grey.

### 10 Spectrogram

1. Open the Spectrogram tab: power against period and time, one panel per channel.
2. Tick "relative to median (dB above each period's median)": short bursts of noise show as
   bright vertical stripes. The tab covers the loaded window; for the hours of a whole record,
   `scripts/site_qc.py` writes `<site>_04_spectrogram.png`.

![Spectrogram](figures/walkthrough/lemi423/14_spectrogram.png)

1. robust (2-98 %): the colour scale.
2. relative to median: each period against its own median.
3. A bright stripe at short periods: a burst of noise (minute 4).
4. Colour bar: drag its ends to change the levels.

### 11 Coherence

1. Choose the remote in the "Remote" box. Left: the local pairs (By-Ex, Bx-Ey); right: against
   the remote's coils. Each line is a band of period (0.01-0.1 s ... 100-1000 s), drawn
   against minutes of the window.
2. Near 1 is good; a band that sags marks periods where the curve will scatter (the
   [primer](remote_reference.md#what-coherence-tells)). Check Bx-rBx and By-rBy before trusting the pair.
3. Finer in time: Step 5 s instead of 30 s, then "Recompute": 28-30 s instead of 7-8 s here
   (2 h at 1000 Hz, with the remote).

![Coherence, Step 30 s](figures/walkthrough/lemi423/15_coherence.png)

1. Remote: E08.
2. Window: 120 s.
3. Step: 30 s.
4. Recompute.
5. Bx-rBx: this site's coil against the remote's; near 1 is good.

![Coherence, Step 5 s](figures/walkthrough/lemi423/15b_coherence_fine.png)

1. Step 5 s: finer in time, Recompute 28-30 s.

Command line, the whole record: `python scripts/site_qc.py <survey.yaml> SITE --remote REMOTE` and `python scripts/psd_qc.py <survey.yaml> SITE --remote REMOTE`

## Clean the data (steps 12-13)

### 12 Filter Data

1. Open Filter Data on the loaded window. "no filters: the window as recorded" means none is
   declared; most sites need none.
2. Where the data show a line that matters (step 8, step 9), press "Add" and pick a kind, such
   as "50 Hz + harmonics" (mains (Hz) 50, harmonics 9, q 30, passes 2). The preview takes
   about 3 s on a 2 h window at 1000 Hz.
3. Compare the same stretch with "Time series:" Before, After and Removed (or Both); untick
   channels under "Show" to see the rest larger. Drag the bar above the spectra up to see them larger.
4. Press "Save filters.yaml". The raw archive stays as recorded; a filtered copy is built when
   a run needs it. The other kinds: [products.md](products.md).

![Filter Data controls](figures/walkthrough/phoenix/16_filter_data_notch.png)

1. Add: adds a filter of the kind picked.
2. The site's filters, applied in this order.
3. mains (Hz).
4. harmonics.
5. Save filters.yaml.

The same 0.2 s of M03, By and Ex shown, before and after "50 Hz + harmonics":

![Before](figures/walkthrough/lemi423/16b_filter_before_02s.png)

1. Before: the raw record with the hum.

![After](figures/walkthrough/lemi423/16c_filter_after_02s.png)

1. After: the hum gone, the natural signal left.

![Removed](figures/walkthrough/lemi423/16d_filter_removed_02s.png)

1. Removed: what the filter took out (raw minus filtered).

![The spectra, before and after](figures/walkthrough/lemi423/16e_filter_spectra.png)

1. The bar above the spectra, dragged up.
2. 50 Hz: the raw peak (dashed grey); the filtered curves have a notch here.
3. 150 Hz, a harmonic, notched too.

### 13 Cross-powers and masks

1. Cross-powers tab: Site, Remote, Window ("whole overlap ..."), Band; press "Compute"
   (17-28 s for 41 h at 1000 Hz).
2. Drag a box round the chunks that stand apart (low coherence, a jump in |Z| or phase).
3. Tick "all bands" to cut that time from every band; unticked, the mask holds for the band
   shown only.
4. Press "Mask selected", then "Save masks": the masks go to `masks.yaml` beside `survey.yaml`.
5. Leaving out bad hours mended a broken dead band where no setting did
   ([run options](run_options.md#what-these-settings-do-not-fix)).

![A chunk selected at 28.96 s](figures/walkthrough/lemi423/19a_crosspowers_selected.png)

1. The chunk that stands apart, selected by dragging a box round it.
2. all bands.
3. Mask selected.

![The chunk masked](figures/walkthrough/lemi423/19_crosspowers_masked.png)

1. The masked chunk, now hollow.
2. Save masks.
3. The site's masks.

## 14 Process with a remote reference

1. Process tab: Processing type "MT impedance and tipper", Station to process, Remote reference
   (filled from the `remote` column). Window start and end (UTC) fill with the overlap.
2. Leave the Run options as they are (only a value you change is passed; each is explained on
   [run_options.md](run_options.md)); "use declared filters" and "apply masks.yaml" stay ticked.
3. Press "Add to queue" ("1 job(s) queued - press Run queue"), then "Run queue". Nothing runs
   until Run queue.
4. The row goes queued, running, done. The products are in `<workspace>\tf\`:
   `<site>_rr-<remote>_<yyyymmdd-hhmm>.edi`, `.xml`, `.h5`, `.json` and a `.png`. The panel
   "Products (EDIs, figures and tensor files written by these jobs)" is below the visible area:
   scroll down.
5. Phoenix: a 150 Hz pair queues `--min-period 0.0269` with nothing changed; for a burst station
   the window fills the burst remote and the Min period itself
   ([Phoenix page](walkthrough_phoenix.md#the-24-khz-bursts)).

![The job queued](figures/walkthrough/lemi423/22_process_queued.png)

1. MT impedance and tipper.
2. Station to process: D02.
3. Remote reference: E08.
4. Window start (UTC), filled with the overlap.
5. Add to queue.
6. Run queue.
7. The queued job: defaults.

Command line: `python scripts/process_rr.py surveys/NAME/survey.yaml LOCAL REMOTE "2021-06-29 06:56" "2021-07-01 00:12"`

## 15 View EDIs and the phase-quadrant check

1. View EDIs tab: tick the EDI under "processed (...)". The "lemimt reference" group stays empty
   on a new survey.
2. Plot "rho and phase"; Phase "-180 to 180 deg".
3. The check: xy phase between 0 and 90 deg, yx between -180 and -90 deg over the band your
   recorder's page names. The console line of the run, "median phases ... (physical
   quadrants)", gives the same check over the band it names.
4. A mode out of its quadrant points to the layout: a reversed line without azimuth 180 or 270,
   or swapped lines or coils ("Ex and Ey swapped", "Hx and Hy swapped" on Metadata).
   More: [commands.md](commands.md#process_rrpy).
5. Phoenix: a burst EDI ends at 0.15 s, so its run's line reads "not judged"; lay it over the
   150 Hz EDI instead.

![The EDI, phase -180 to 180 deg](figures/walkthrough/lemi423/26_view_edis_phase_unfolded.png)

1. The EDI, ticked: D02 rr E08.
2. rho and phase.
3. -180 to 180 deg.
4. Phase: xy between 0 and 90 deg, yx between -180 and -90 deg.

Reading a response:

- Smooth: each period averages over a volume of rock, so curves change gently; a lone jump is noise.
- Phase: xy above 45 deg says the rock grows more conductive with depth there; below 45, more resistive.
- Error bars: small where the data are clean; large ones usually sit where Coherence sagged.
- Diagonals: Zxx, Zyy (in the EDI, not drawn) small beside Zxy, Zyx read as a simple earth, large as a complex one, in the frame the sensors were laid in (nothing is rotated).
- Notes: keep a line per site on what the data look like, in the `notes` column of Metadata.

## Per recorder

| | LEMI-423 | EDL PR6-24 | Phoenix MTU-5C |
|---|---|---|---|
| Instrument | `lemi423` | `edl` | `phoenix` |
| channels recorded | `Ex Ey Bx By` | `Ex Ey Bx By Bz` | `E and H` |
| Calibration | `sensors/l120n.rsp`, copied | none (fluxgates) | `*.rxcal.json`, `*.scal.json` in `sensors/`, yours to copy |
| Position | from the files | from the site table only | from the files |
| Rate of the walk | 1000 Hz | 10 Hz | 150 Hz |
| Quadrant band | 10-100 s | 100-1000 s | 10-100 s |

## After this

- Stacks of several remotes: the Stacks tab, hidden until the window is started with
  `python -m mt_workbench --stacks` (or after `set MT_WORKBENCH_STACKS=1` in the prompt);
  [gui.md](gui.md#stacks).
- Telluric and magnetic tensors between sites: [tensors.md](tensors.md).
- A whole line of sites from a plan file: [campaigns.md](campaigns.md).
- One EDI per site and the delivered frame: [commands.md](commands.md#merge-and-deliver).
