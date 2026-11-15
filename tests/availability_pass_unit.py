# -*- coding: utf-8 -*-
"""
Unit test for the availability chart's row pass after its reads (run headless)

A survey of 80 sites, P01-P80, at 1 Hz holds an empty placeholder archive
per site and a basemap.json (so no fetch starts). Their runs come from a
stand-in for `availability_model.read_runs` that waits 20 ms per archive,
so the chart's five batches of 16 land one after another. A `State` opens
the survey and an `AvailabilityChart` is driven as the Stacks tab drives
it: `reload()`, then a band recipe (H, base, rule). `AvailabilityChart._compute`
is wrapped to count its calls, and the status line is sampled while the
batches land.

Each case runs twice: with the chart as it is, and with the chart's
`_read_done` replaced by the form kept in this test, which marks the rows
stale after every batch (the reference). The cases: every read succeeds;
the reads of P02 and P05 (first batch) and P40 (third batch) raise OSError.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/availability_pass_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. in either case, a pass of the rows runs while a batch is queued or in
   flight and no masks load has landed since the last pass (a pass made
   by a batch landing before the last one);
2. in either case, the passes from `reload()` until the reads are done
   number more than 3 (the reload pass, the masks pass, the pass after
   the last batch), while the reference makes at least one per batch;
3. in either case, the rows after the reads (site, group, runs, members,
   reasons, the unreadable texts) or the runs cache differ from the
   reference's; or in the error case P02, P05 and P40 do not read
   "archive unreadable: OSError: ...";
4. while the batches land, the status line never says "reading archives:
   N of 80 read" with 0 < N < 80, or the counts it says go down;
5. a Qt slot raised;
6. a mutant `_read_done` that never marks the rows stale passes clause 3
   (so clause 3 can tell rows left from an earlier pass).
"""

from __future__ import annotations

import os
import shutil
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench import stacks  # noqa: E402
from mt_workbench.gui import availability  # noqa: E402
from mt_workbench.gui import availability_model as model  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402

SCRATCH = scratch_dir("availability_pass_unit")
SITES = [f"P{i:02d}" for i in range(1, 81)]
FAILING = {"P02", "P05", "P40"}
T0 = pd.Timestamp("2024-01-10 00:00", tz="UTC")
PROCESSING = {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0,
              "notch_frequencies": [50.0, 150.0]}
RECIPE = {"field": "H", "use": "base", "method": "band_mean", "sample_rate": 1, "members": "rule"}
READ_S = 0.02

SLOT_ERRORS: list[str] = []
PASSES: list[dict] = []  # per pass of the rows: what the chart held when it ran
failures: list[str] = []
_real_compute = availability.AvailabilityChart._compute
_real_read_runs = model.read_runs
_real_masks_read = availability.AvailabilityChart._masks_read
MASKS_LANDED: list[float] = []
FAIL_NOW: set[str] = set()


def check(clause: int, ok: bool, msg: str) -> None:
    """Print a PASS or FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + f"{clause}. {msg}")
    if not ok:
        failures.append(f"{clause}. {msg}")


def _record_slot_error(exc_type, exc, tb) -> None:
    """Record an exception raised inside a Qt slot (PySide6 prints it instead of raising)."""
    SLOT_ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.stderr.write(SLOT_ERRORS[-1])


def at(hours: float) -> int:
    """Return T0 plus `hours` as ns since the epoch."""
    return int(T0.value + round(hours * 3.6e12))


def _fake_read_runs(path, site: str, survey_name: str) -> dict:
    """Stand-in for `availability_model.read_runs`: 20 ms per archive, OSError for the sites of FAIL_NOW."""
    time.sleep(READ_S)
    if site in FAIL_NOW:
        raise OSError(f"{site} is held by a writer")
    k = int(site[1:])
    runs = [(at(k % 7), at(k % 7 + 10 + k % 3))]
    return {"all": runs, "H": list(runs), "E": [] if k % 2 else list(runs), "dc": {}}


def _counted_compute(self):
    """`AvailabilityChart._compute`, recorded with the reads pending and the masks landed at its start."""
    PASSES.append({"pending": self.reads_pending(), "masks": len(MASKS_LANDED), "time": time.time()})
    return _real_compute(self)


def _counted_masks_read(self, key, value):
    """`AvailabilityChart._masks_read`, recorded."""
    MASKS_LANDED.append(time.time())
    return _real_masks_read(self, key, value)


def reference_read_done(self) -> None:
    """The chart's `_read_done` before the one pass: the rows are marked stale after every batch."""
    self._thread = None
    self._in_flight = []
    self._recompute()
    self.state.archive_lock.release(self)


def mutant_read_done(self) -> None:
    """Mutant of `_read_done`: the rows are never marked stale after a batch."""
    self._thread = None
    self._in_flight = []
    self.state.archive_lock.release(self)


def write_survey(folder: Path) -> Path:
    """Write the 80-site survey with placeholder archives and a basemap.json; return survey.yaml."""
    if folder.exists():
        shutil.rmtree(folder)
    mth5 = folder / "work" / "mth5"
    mth5.mkdir(parents=True)
    (folder / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    for site in SITES:
        (mth5 / f"{site}.h5").write_bytes(b"")
    survey = {"name": "pass_unit", "instrument": "lemi424", "sample_rate": 1, "timezone": "UTC",
              "data_root": str(folder / "no_drive"), "workspace": str(folder / "work"),
              "processing": PROCESSING, "sites": {s: {} for s in SITES}}
    path = folder / "survey.yaml"
    path.write_text(yaml.safe_dump(survey, sort_keys=False), encoding="utf-8")
    return path


def run_case(app, label: str, failing: set[str]) -> dict:
    """Open the survey, reload the chart, set the recipe and wait for the reads; return what was seen."""
    PASSES.clear()
    MASKS_LANDED.clear()
    FAIL_NOW.clear()
    FAIL_NOW.update(failing)
    survey_yaml = write_survey(SCRATCH / label)
    state = State(REPO)
    chart = availability.AvailabilityChart(state)
    statuses: list[str] = []
    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        chart.reload()
        chart.set_recipe(stacks.Recipe.from_mapping("STK_P", RECIPE))
        end = time.time() + 60
        started = False
        while time.time() < end:
            app.processEvents()
            statuses.append(chart.status.text())
            started = started or chart.reads_pending() > 0
            if started and chart.reads_pending() == 0 and not chart._dirty and state.masks_reader.request():
                break
            time.sleep(0.005)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)
        rows = chart.rows()
        cache = {site: chart.cache.get(state.survey, site, state.archive_path(site)) for site in SITES}
        return {"passes": list(PASSES), "masks": list(MASKS_LANDED), "rows": rows, "cache": cache,
                "statuses": statuses}
    finally:
        chart.wait()
        state.masks_reader.wait()
        chart.close()
        app.processEvents()


def read_counts(statuses: list[str]) -> list[int]:
    """Return the N of each status 'reading archives: N of 80 read', in order."""
    out = []
    for text in statuses:
        marker = "reading archives: "
        if marker in text and " of 80 read" in text:
            out.append(int(text.split(marker, 1)[1].split(" of ", 1)[0]))
    return out


def main() -> int:
    """Run both cases with the chart as it is and with the reference; return 0 on success."""
    print(f"mt_workbench imported from {mt_workbench.__file__}")
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    sys.excepthook = _record_slot_error
    app = QApplication.instance() or QApplication(sys.argv)
    availability.AvailabilityChart._compute = _counted_compute
    availability.AvailabilityChart._masks_read = _counted_masks_read
    model.read_runs = _fake_read_runs
    real_read_done = availability.AvailabilityChart._read_done
    try:
        for case, failing in (("plain", set()), ("errors", FAILING)):
            seen = run_case(app, f"{case}_module", failing)
            availability.AvailabilityChart._read_done = reference_read_done
            try:
                ref = run_case(app, f"{case}_reference", failing)
            finally:
                availability.AvailabilityChart._read_done = real_read_done
            passes, ref_passes = seen["passes"], ref["passes"]
            # a pass while reads are pending is made by a batch landing unless a masks load landed since the last
            made_by_batch = [i for i in range(1, len(passes)) if passes[i]["pending"] > 0
                             and passes[i]["masks"] == passes[i - 1]["masks"]]
            check(1, not made_by_batch,
                  f"{case}: {len(made_by_batch)} passes while reads were pending with no masks load since "
                  f"the pass before (pending at each pass: {[p['pending'] for p in passes]})")
            check(2, len(passes) <= 3 and len(ref_passes) >= 5,
                  f"{case}: {len(passes)} passes until the reads were done (want <= 3); the reference made "
                  f"{len(ref_passes)} (want >= 5, one per batch)")
            same_rows = seen["rows"] == ref["rows"] and len(seen["rows"]) == 80
            same_cache = seen["cache"] == ref["cache"]
            unreadable = {r.site: r.reason for r in seen["rows"] if (r.reason or "").startswith(
                model.UNREADABLE + "OSError")}
            want_unreadable = set(failing)
            check(3, same_rows and same_cache and set(unreadable) == want_unreadable,
                  f"{case}: {len(seen['rows'])} rows equal to the reference's: {same_rows}; runs cache equal: "
                  f"{same_cache}; unreadable rows {sorted(unreadable)} (want {sorted(want_unreadable)})")
            counts = read_counts(seen["statuses"])
            between = [n for n in counts if 0 < n < 80]
            check(4, bool(between) and counts == sorted(counts),
                  f"{case}: status counts seen while the batches landed {sorted(set(counts))} "
                  f"(want some between 0 and 80, never going down)")
        availability.AvailabilityChart._read_done = mutant_read_done
        try:
            mutant = run_case(app, "mutant", set())
        finally:
            availability.AvailabilityChart._read_done = real_read_done
        check(6, mutant["rows"] != ref["rows"],
              f"the mutant _read_done gives rows equal to the reference's: {mutant['rows'] == ref['rows']} "
              f"(want False; rows with runs {sum(r.runs is not None for r in mutant['rows'])} of 80)")
    finally:
        availability.AvailabilityChart._compute = _real_compute
        availability.AvailabilityChart._masks_read = _real_masks_read
        availability.AvailabilityChart._read_done = real_read_done
        model.read_runs = _real_read_runs
    check(5, not SLOT_ERRORS, f"{len(SLOT_ERRORS)} Qt slot errors")
    print()
    if failures:
        print(f"{len(failures)} FAILED:")
        for line in failures:
            print("  " + line)
        return 1
    print("PASS  availability_pass_unit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
