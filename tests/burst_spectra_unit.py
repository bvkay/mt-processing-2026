# -*- coding: utf-8 -*-
"""
Unit test for the Spectra tab's PSD of a burst window (mt_workbench.gui.segment, mt_workbench.timefreq)

A synthetic 10-minute window at 2400 Hz holds 20 bursts of 2 s every 30 s
(the gaps zeroed and listed, as `load_segment` gives a burst archive's
window). Every burst of hx and ex is white noise of standard deviation 1
(one-sided density 2 / fs) plus a 50 Hz line and its third harmonic, 150
Hz, of amplitude 1; a remote segment holds the same bursts of r_hx noise
less five (`REMOTE_LEFT_OUT`: zeroed and listed in the remote's gaps), so
the remote's spectrum is right only when cut with the remote's own gaps
(cut with the local's, five zeroed bursts pull its white level about 25 %
low). The PSD is what the Spectra tab draws: `compute_segment_qc(...,
bursts=True)`, or, on code without that argument, `compute_segment_qc` as
it was (the spectrum of the gated record).

Usage:
    python tests/burst_spectra_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**, for hx and ex of the local segment and r_hx of the
remote,
  - the white level (median PSD over 200-1000 Hz) is not within 10 % of
    2 / fs;
  - the largest value in 40-60 Hz is not within 0.5 Hz (one bin of a 2 s
    burst) of 50 Hz, or in 140-160 Hz within 0.5 Hz of 150 Hz;
  - either line does not stand at least 20 dB over the median of its
    20 Hz neighbourhood;
  - or the QC does not count the 20 bursts, or the segment's arrays are
    changed by it.
The gated-record spectrum of the code before fails the white level by a
factor of about 15 (2 s of samples in every 30 s).
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from mt_workbench.gui.segment import Segment, compute_segment_qc  # noqa: E402

FS = 2400.0
WINDOW_S, BURST_S, EVERY_S, OFFSET_S = 600, 2.0, 30.0, 0.5
REMOTE_LEFT_OUT = (3, 7, 11, 15, 18)  # the remote's bursts missing from its window
T0 = pd.Timestamp("2020-12-06 03:56:13+00:00")


def burst_segment(station: str, comps: list[str], seed: int, lines: bool, left_out: tuple = ()) -> Segment:
    """Return a window of 20 bursts of white noise (and the two lines when `lines`), gaps zeroed and listed.

    The bursts numbered in `left_out` are missing: their samples are zero
    and lie in the gaps.
    """
    rng = np.random.default_rng(seed)
    n = int(WINDOW_S * FS)
    starts = [int((OFFSET_S + k * EVERY_S) * FS) for k in range(int(WINDOW_S // EVERY_S)) if k not in left_out]
    length = int(BURST_S * FS)
    covered = [(a, a + length) for a in starts]
    gaps, cursor = [], 0
    for a, b in covered:
        if a > cursor:
            gaps.append((cursor, a))
        cursor = b
    gaps.append((cursor, n))
    arrays = {}
    t = np.arange(n) / FS
    for comp in comps:
        x = np.zeros(n, dtype="float32")
        for a, b in covered:
            piece = rng.standard_normal(b - a)
            if lines:
                piece += np.sin(2 * np.pi * 50.0 * t[a:b]) + np.sin(2 * np.pi * 150.0 * t[a:b] + 0.3)
            x[a:b] = piece
        arrays[comp] = x
    return Segment(station=station, survey="s", t0=T0, sample_rate=FS, n=n, arrays=arrays,
                   offsets={c: 0.0 for c in comps}, gains={c: 1.0 for c in comps}, gaps=gaps)


def stage0(qc, comp: str) -> tuple[np.ndarray, np.ndarray]:
    _fs, freqs, row = qc.psd_stages[0]
    return freqs, row[comp]


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    local = burst_segment("B01H", ["hx", "hy", "ex", "ey"], 1, True)
    remote = burst_segment("R01H", ["hx", "hy"], 2, False, left_out=REMOTE_LEFT_OUT)
    copies = {c: a.copy() for c, a in local.arrays.items()}
    new_code = "bursts" in inspect.signature(compute_segment_qc).parameters
    print(f"  compute_segment_qc {'with' if new_code else 'WITHOUT'} the bursts argument")
    qc = compute_segment_qc(local, remote, **({"bursts": True} if new_code else {}))
    white = 2.0 / FS
    for comp, has_lines in (("hx", True), ("ex", True), ("r_hx", False)):
        if not qc.psd_stages or comp not in qc.psd_stages[0][2]:
            check(f"{comp}: a PSD", False, "no stage holds it")
            continue
        freqs, psd = stage0(qc, comp)
        band = (freqs >= 200) & (freqs <= 1000)
        ratio = float(np.median(psd[band])) / white
        check(f"{comp}: white level within 10 % of 2/fs", abs(ratio - 1.0) <= 0.10, f"median / (2/fs) = {ratio:.3f}")
        if not has_lines:
            continue
        for f0 in (50.0, 150.0):
            near = (freqs >= f0 - 10) & (freqs <= f0 + 10)
            k = int(np.argmax(np.where(near, psd, -np.inf)))
            stands = 10 * np.log10(psd[k] / np.median(psd[near]))
            check(f"{comp}: the {f0:g} Hz line at {f0:g} Hz +- 0.5 Hz, 20 dB or more over its neighbourhood",
                  abs(freqs[k] - f0) <= 0.5 and stands >= 20.0, f"peak at {freqs[k]:.3f} Hz, {stands:.1f} dB")
    check("the QC counts the 20 bursts", getattr(qc, "bursts", None) == 20, f"bursts {getattr(qc, 'bursts', None)}")
    check("the segment's arrays are unchanged", all(np.array_equal(copies[c], local.arrays[c]) for c in copies))
    print()
    print(f"FAIL  burst_spectra_unit: {len(failed)} check(s)" if failed else "PASS  burst_spectra_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
