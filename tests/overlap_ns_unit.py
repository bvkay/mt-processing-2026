# -*- coding: utf-8 -*-
"""
Unit test for the ns two run lists share (mt_workbench.gui.availability_model.overlap_ns)

`overlap_ns` sums the overlap of every run of one list with every run of
the other. It was a double loop over the two lists, which took minutes on a
survey of burst sites (one run per 2 s burst: two sites of 6000 runs are 36
million pairs, and the availability chart asks for every site against every
reference when a survey opens). The double loop is kept here as the
reference (`double_loop`), and the function is compared with it. No Qt, no
archive.

Usage:
    python tests/overlap_ns_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - for any of 400 seeded random pairs of run lists (0 to 40 runs each, in
    any order, some overlapping others of their own list, some of no length,
    some ending before they start, some touching, some shared by both
    lists) the function does not return exactly the double loop's integer;
  - it does not for the named cases: an empty list; one run inside
    another; runs that only touch; two lists of the same runs; a run of no
    length; a run that ends before it starts;
  - for two burst sites of 6000 runs each (2 s every 30 s, the second site
    starting 7 s later) it does not return the double loop's value on the
    first 300 runs of each, or does not return 6000 times 2 s for a site
    against itself, or takes 2 s or more for the two whole lists (the
    double loop takes over ten seconds for them);
  - given those two burst lists as numpy int64 arrays, or as tuples of
    numpy integers, it does not return the double loop's integer as a
    Python int, or raises or warns (numpy integer overflow: sums of 6000
    starts near 1.8e18 ns pass the int64 range, where the double loop's
    differences never do).
"""

from __future__ import annotations

import random
import sys
import time
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mt_workbench.gui.availability_model import overlap_ns  # noqa: E402

S = 1_000_000_000  # ns in a second
T0 = 1_762_929_553 * S  # 2025-11-12 06:39:13 UTC, ns since the epoch


def double_loop(a, b) -> int:
    """The sum as it was computed: every run of `a` against every run of `b`."""
    return sum(max(0, min(e1, e2) - max(s1, s2)) for s1, e1 in a for s2, e2 in b)


def random_runs(rng: random.Random) -> list[tuple[int, int]]:
    """Return 0 to 40 runs near T0: any order, overlaps, no length and reversed runs among them."""
    runs = []
    for _ in range(rng.randint(0, 40)):
        start = T0 + rng.randint(0, 3600) * S + rng.choice((0, 0, 1, 500_000_000))
        kind = rng.random()
        if kind < 0.08:
            end = start  # no length
        elif kind < 0.14:
            end = start - rng.randint(1, 30) * S  # ends before it starts
        else:
            end = start + rng.randint(1, 600) * S + rng.choice((0, 0, 41_667))
        runs.append((start, end))
    return runs


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    rng = random.Random(20261207)
    wrong, nonzero = [], 0
    for k in range(400):
        a, b = random_runs(rng), random_runs(rng)
        if k % 5 == 0 and a:  # some runs shared by both lists
            b = b + rng.sample(a, min(3, len(a)))
        want, got = double_loop(a, b), overlap_ns(a, b)
        nonzero += want > 0
        if got != want or isinstance(got, bool):
            wrong.append((k, want, got))
    check("400 random pairs of run lists give the double loop's integer", not wrong and nonzero > 300,
          f"{len(wrong)} differ, {nonzero} of 400 with an overlap; first {wrong[:1]}")

    named = {
        "an empty list": ([], [(T0, T0 + 5 * S)]),
        "both empty": ([], []),
        "one run inside another": ([(T0, T0 + 100 * S)], [(T0 + 10 * S, T0 + 20 * S)]),
        "runs that only touch": ([(T0, T0 + 10 * S)], [(T0 + 10 * S, T0 + 20 * S)]),
        "the same runs twice": ([(T0, T0 + 10 * S), (T0 + 30 * S, T0 + 32 * S)],) * 2,
        "a run of no length": ([(T0 + 5 * S, T0 + 5 * S)], [(T0, T0 + 10 * S)]),
        "a run that ends before it starts": ([(T0 + 8 * S, T0 + 2 * S)], [(T0, T0 + 10 * S)]),
        "overlapping runs in one list": ([(T0, T0 + 10 * S), (T0 + 5 * S, T0 + 15 * S)], [(T0 + 4 * S, T0 + 12 * S)]),
    }
    for name, (a, b) in named.items():
        want, got = double_loop(a, b), overlap_ns(a, b)
        check(name, got == want and overlap_ns(b, a) == want, f"{got} against {want}")

    # two burst sites: 6000 runs of 2 s every 30 s, the second site 7 s later (so no burst of one meets one of the
    # other) and a third 1 s later (each burst shares 1 s with the first site's)
    burst = [(T0 + 30 * k * S, T0 + 30 * k * S + 2 * S - 41_667) for k in range(6000)]
    later7 = [(s + 7 * S, e + 7 * S) for s, e in burst]
    later1 = [(s + 1 * S, e + 1 * S) for s, e in burst]
    head = slice(0, 300)
    check("burst sites, first 300 runs: the double loop's value",
          overlap_ns(burst[head], later1[head]) == double_loop(burst[head], later1[head]) > 0
          and overlap_ns(burst[head], later7[head]) == double_loop(burst[head], later7[head]) == 0,
          f"{overlap_ns(burst[head], later1[head])} and {overlap_ns(burst[head], later7[head])}")
    started = time.perf_counter()
    whole = overlap_ns(burst, burst)
    shifted = overlap_ns(burst, later1)
    took = time.perf_counter() - started
    check("a burst site against itself shares every burst whole", whole == 6000 * (2 * S - 41_667), f"{whole}")
    check("6000 bursts against 6000 bursts shifted by 1 s share 1 s less a sample each",
          shifted == 6000 * (S - 41_667), f"{shifted}")
    check("two lists of 6000 runs take under 2 s (the double loop: over ten)", took < 2.0, f"{took:.3f} s for two calls")

    as_arrays = (np.array(burst, dtype=np.int64), np.array(later1, dtype=np.int64))
    as_tuples = tuple([(np.int64(s), np.int64(e)) for s, e in runs] for runs in (burst, later1))
    for name, (a, b) in (("numpy int64 arrays", as_arrays), ("tuples of numpy integers", as_tuples)):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                got = overlap_ns(a, b)
            except Exception as exc:  # noqa: BLE001 (any raise fails the check)
                got = exc
        check(f"{name}: the double loop's integer, a Python int, no warning",
              type(got) is int and got == 6000 * (S - 41_667) and not caught,
              f"{got!r} ({type(got).__name__}), {len(caught)} warning(s)"
              f"{': ' + str(caught[0].message) if caught else ''}")

    print()
    print(f"FAIL  overlap_ns_unit: {len(failed)} check(s)" if failed else "PASS  overlap_ns_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
