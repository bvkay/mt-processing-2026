# -*- coding: utf-8 -*-
"""
Unit test for the Spectrogram tab's image of a burst window (mt_workbench.gui.segment, mt_workbench.timefreq)

The synthetic window of `burst_spectra_unit` (10 minutes at 2400 Hz, 20
bursts of 2 s every 30 s; hx and ex white noise of density 2 / fs plus a
50 Hz line and its 150 Hz harmonic) goes through `compute_segment_qc(...,
bursts=True)`, or, on code without that argument, `compute_segment_qc` as
it was. `SegmentQC.spectrograms` is what the tab draws.

Usage:
    python tests/burst_spectrogram_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**, for hx and ex,
  - the image does not have one column per burst (20), at the bursts'
    middles (1.5 s, 31.5 s, ... from the window's start);
  - any value of it is not finite;
  - its periods do not run from about 2 / fs (within one bin) to 2 s, the
    burst's length (within one bin);
  - the median over the bursts of the bins of 200-1000 Hz is not within
    1 dB of 10 log10(2 / fs);
  - the bin holding 50 Hz does not stand 6 dB or more over the median of
    the bins of 60-120 Hz in every burst.
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui.segment import compute_segment_qc  # noqa: E402
from burst_spectra_unit import BURST_S, EVERY_S, FS, OFFSET_S, burst_segment  # noqa: E402


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    local = burst_segment("B01H", ["hx", "hy", "ex", "ey"], 1, True)
    new_code = "bursts" in inspect.signature(compute_segment_qc).parameters
    print(f"  compute_segment_qc {'with' if new_code else 'WITHOUT'} the bursts argument")
    qc = compute_segment_qc(local, **({"bursts": True} if new_code else {}))
    middles = OFFSET_S + BURST_S / 2 + EVERY_S * np.arange(20)
    white_db = 10 * np.log10(2.0 / FS)
    for comp in ("hx", "ex"):
        t, periods, db = qc.spectrograms[comp]
        db = np.asarray(db, dtype=float)
        check(f"{comp}: one column per burst at its middle", t.shape == (20,) and np.allclose(t, middles, atol=1e-6),
              f"{t.size} column(s), first {t[:2]}")
        check(f"{comp}: every value finite", db.size > 0 and bool(np.isfinite(db).all()),
              f"shape {db.shape}, finite {int(np.isfinite(db).sum())} of {db.size}")
        step = 10 ** (1 / 8)
        check(f"{comp}: periods from about 2/fs to the burst's 2 s",
              periods.size > 0 and periods.min() <= 2 / FS * step and periods.max() >= BURST_S / step
              and periods.max() <= BURST_S, f"{periods.min() if periods.size else None} to "
                                            f"{periods.max() if periods.size else None} s")
        if not (db.ndim == 2 and db.shape[0] == 20 and np.isfinite(db).all()):
            continue
        freqs = 1.0 / periods
        band = (freqs >= 200) & (freqs <= 1000)
        level = float(np.median(db[:, band]))
        check(f"{comp}: white level within 1 dB of 10 log10(2/fs)", abs(level - white_db) <= 1.0,
              f"{level:.2f} dB vs {white_db:.2f} dB")
        k50 = int(np.argmin(np.abs(np.log(periods * 50.0))))
        ref = (freqs >= 60) & (freqs <= 120)
        stands = db[:, k50] - np.median(db[:, ref], axis=1)
        check(f"{comp}: the 50 Hz bin 6 dB or more over 60-120 Hz in every burst", bool((stands >= 6.0).all()),
              f"least {stands.min():.1f} dB (bin at {1 / periods[k50]:.1f} Hz)")
    print()
    print(f"FAIL  burst_spectrogram_unit: {len(failed)} check(s)" if failed else "PASS  burst_spectrogram_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
