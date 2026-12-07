# Run options: what the processing settings do

The Process tab's "Run options" box sets how `scripts/process_rr.py` runs aurora. Every control
starts at the survey's `processing:` block, or at the built-in value where the block says
nothing; only a control moved off its start is passed as a flag ("only what you change is
passed"). For a first run, change nothing. Each change is for one run; to change every run,
edit `survey.yaml` (second table). One exception: for a station faster than the survey (a
Phoenix burst site `<site>H` at 24 kHz) Min period starts at that site's own shortest period.

![Run options with Advanced (aurora estimator) open](figures/walkthrough/run_options.png)

The numbers in the figure are the # column of the table below.

The defaults below are those of a survey made with New survey at 100 Hz or more (LEMI-423;
Phoenix at 150 Hz the same but for Min period, see the second table). Below 100 Hz (EDL at
10 Hz) New survey writes Min period 2 / rate (0.2 s at 10 Hz), Max period 100000 s, no notch.

| # | Label | Default | What it does | Change it when | Cost |
|---|---|---|---|---|---|
| 1 | Min period | 0.005 s | Shortest period estimated. Every band edge is laid out from it, so a change moves every period of the product. A burst station shows its own 0.00016667 s (1/6000 s, 8 decimals) and passes nothing unless changed. | Leave at the survey's value (a burst station: at its own). | - |
| 2 | Max period | 5000 s | Longest period estimated; the deepest decimation level ends there. | Leave at the survey's value. | Longer periods rest on few windows (see 9). |
| 3 | Periods per decade | 10 | Bands per decade of period (6 per decimation level). | Leave at 10. | Fewer, wider bands average more harmonics; they did not mend a broken band (below). |
| 4 | Notch (Hz) | 50, 150 | Cuts a guard of +/-8 % round each frequency out of the bands, so no band takes in that line. | The spectra show another strong steady line. | Bands round each line are trimmed or dropped. |
| 5 | Output tag suffix | empty | Text added to the end of the product names: `nofilt` gives `..._nofilt.edi`. | To tell two runs of one pair apart. | - |
| 6 | Engine | aurora | The estimator. "mantle" is greyed out: MANTLE is not part of the student install. | - | - |
| 7 | Window samples | 128 | FFT window length on every decimation level. Every band keeps its period and spans window/128 times the harmonics. | Leave at 128. | Longer windows give fewer windows per band. |
| 8 | Min bin | layout's own | Lowest band edge of each decimated level, in FFT harmonics (6.4 at 1000 Hz with Min period 0.005 s). Raised, the foot bands of a level move to the top of the next. | Leave at the default. | - |
| 9 | Min band windows | 2 | A period whose band rests on fewer STFT windows is not written; 0 keeps every period. A one-window band gives errors that mean nothing. | Leave at 2. | - |
| 10 | use declared filters | on | Processes each site from its filtered archive, built from the filters set on Filter Data. Off adds `--no-filters` (raw archives). A burst site takes none of its recorded site's filters: with none of its own it is read raw with the box on. | Off once, to compare with and without filters. | After a filter change the first run builds the filtered archive. |
| 11 | apply masks.yaml | on | Leaves out the times masked on Cross-powers (the label counts the masks of each site). Greyed and ticked when there are none. | Off once, to compare with and without masks. | - |
| 12 | Advanced (aurora estimator) | closed | Opens the controls 13-22; each starts at the value a run uses without its flag. | - | - |
| 13 | Taper | hann | Window shape before the FFT. Hann keeps a strong 50 Hz line in its own band; boxcar (aurora's own) leaks it into bands tens of Hz wide. | Leave at hann. | - |
| 14 | Overlap | 25 % | How much each STFT window overlaps the next. Left at 25 %, the deepest levels (window over 600 s) use 75 %; any other value applies to every level. | Leave at 25 %. | More overlap: more windows, not independent ones. |
| 15 | Min windows | 0 | Acts on band masks only: a mask that would leave a band fewer windows than this is not applied there. | Leave at 0. | - |
| 16 | pre-whitening (first difference) | on | Differences each series before the FFT and undoes it after. Unticked, it greys 22. | Leave on. | - |
| 17 | Max iterations | 10 | Rounds of the robust (Huber) regression. | Leave at 10. | - |
| 18 | Redescending | 2 | Rounds of the second, harder down-weighting of outliers. | Leave at 2. | - |
| 19 | r0 | 1.50 | Huber threshold, in residual standard deviations; lower down-weights more data. | Leave at 1.50. | - |
| 20 | u0 | 2.80 | Threshold of the redescending rounds. | Leave at 2.80. | - |
| 21 | Tolerance | 0.0050 | Convergence tolerance of the regression. | Leave at the default. | - |
| 22 | AR prewhitening order (0 = first difference) | 0 | 0 pre-whitens with the first difference (16). N of 1 or more passes `--prewhiten-ar N`: an AR(N) model is fitted to each channel over each run, and each channel is recoloured by its own model. | Leave at 0: an expert option with no benefit shown (below). | Far more time and memory than 0 (below). |

Row 22, measured on D02 rr E08 (4 h at 1000 Hz, 7 Dec 2026): the first difference took 20 s
and 2.3 GiB; AR(1) took 469 s and 9.8 GiB and matched it except at 367-584 s, where it was
worse; AR(3) and AR(5) stopped after 57 and 98 min on an unstable fit, with no EDI. The fit's
memory grows with the order and the longest run, so a run is refused before aurora starts when
the fit would need more than the memory available (0.7 GiB per order per million samples of the
longest run), and for a site whose median run lasts under 60 s. The box is greyed, with the
reason in its tooltip, when pre-whitening is unticked, when the pair holds a burst site, or
when the installed libraries cannot fit an AR model.

Two traps of the window as it is (7 Dec 2026):
- A Phoenix survey's Min period is 0.026878... s; the box shows 0.0269 and every Add to queue
  of a 150 Hz pair passes `--min-period 0.0269` although nothing was changed (every band moves
  by 0.08 %). A burst station passes nothing; a value typed at a 150 Hz station comes back
  after a look at a burst station.
- `overlap:` in `survey.yaml` is used by the run, but the Overlap box still shows 25 %, and
  setting the box to 25 % does not override it.

## The `processing:` block of survey.yaml

A key here sets the start of its control for every run of the survey.

| Key | Control | New survey writes | Notes |
|---|---|---|---|
| `min_period`, `max_period` | 1, 2 | 0.005, 5000 (below 100 Hz: 2 / rate, 4 s below 2 Hz; 100000) | Phoenix: 4**(22/6)/6000 s, so the 150 Hz bands share edges with the 24 kHz bursts'; a burst site takes its own 1/6000 s |
| `periods_per_decade` | 3 | 10 | |
| `notch_frequencies` | 4 | [50.0, 150.0] (none below 100 Hz) | |
| `notch_fraction` | - | not written (0.08) | half-width of each notch guard |
| `window` | 7 | not written (128) | |
| `min_bin` | 8 | not written (layout's own) | |
| `min_band_windows` | 9 | 2 below 100 Hz, else not written (2) | |
| `overlap` | 14 | not written (25 %, 75 % on the deepest levels) | every level |
| `overlap_long` | - | not written (75 %) | levels whose window lasts over 600 s only; the code notes that 75 % makes their printed errors about 1.8 times too small |
| `factor` | - | not written (4) | decimation factor between levels; leave at 4 |

## What these settings do not fix

Measured on one survey: Yorke Peninsula 2025, LEMI-423 at 1000 Hz, 19 Nov 2026. Six site pairs
had a rough, broken curve at 1-15 s (the dead band); two smooth pairs were controls. 135 runs
tried one setting at a time and in combinations:
- Window samples 256, 512 and 1024, a decimation factor of 2, Min bin 10 and 12, r0/u0 of 1/2
  and 3/5, 50/10 iterations, Overlap 50 and 75 %, boxcar and dpss tapers, pre-whitening off and
  MANTLE: none mended 1-15 s. Most made it rougher, or moved the good 20-200 s part.
- 5 or 3 periods per decade only averaged: still rough, and 20-200 s moved.
- What mended it was leaving out time: the daytime hours (06:00-19:00 local) and the 10 min
  stretches where the two sites' magnetic fields agreed poorly (coherence under 0.5), in
  0.3-30 s only, at both sites. That passed at all three pairs held back for the test, with
  nothing moved outside 0.3-30 s. Leaving out the same amount of time at random did far less
  (each selection came out 10 to 27 times smoother than its random control).

For a broken band, look at the data and mask the bad hours (the masks step of the
[walk-through](walkthrough.md)) before turning these controls. More: [commands.md](commands.md#process_rrpy).
