# -*- coding: utf-8 -*-
"""
Unit test for the Cross-powers tab's recommended remote on its first show

Runs headless, with no archive read. A scratch survey declares sites A01
to A12 and D01, 250 km away, which declares A05 as its remote (empty
placeholder archives, so each is listed; a basemap.json, so no fetch
starts). A fourteenth archive, STK, is a stack: archived, not a recorded
site. The span reads of the tab's hidden window bar go through
`State.spans.read`, which is replaced on the instance by a reader of made
spans that waits 10 ms per read. A01 recorded
four days; A02 and A03, the nearest, overlap it ten hours; the others
overlap it whole, so the rule (`site_map.PairSummary`: half the record,
the nearest) picks A04, which is not the first item of the remote list.
Each case builds a `State` and a `CrossPowerTab`, opens the survey with the
tab hidden, shows it and lets every queued span read land, counting the
calls of `State.recorded_sites` during the show (the rule's first step).

Cases: A01 (plain); D01 (a declared remote); A01 shown, then D01 chosen
after three reads landed; A01 with the last read (STK's) failing; A01
shown, then A12 chosen after three reads landed while the others are
queued. The QC window read of a placeholder archive fails, so every case
shows a window read that fails while the span reads land: the window
reads (`_windows_for`) and the `give_up` emissions of the archive lock
are counted in the plain case, and after the show A01's archive is given
a new modification time and the window list filled again.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/crosspower_recommend_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. (plain) after the first show of A01 the selected remote is not A04,
   or not what the tab's rule answers once every span is known; or the
   rule was worked out (`State.recorded_sites` called) more than once
   during the show's span reads;
2. (declared) the selected remote of D01 is not A05 after the show, or
   the rule was worked out during the show; or, with D01 chosen after A01
   was shown and three reads landed, D01 shows another remote than A05
   at a span read that lands while others are queued;
3. (failing last read) with the last read failing, the selected remote
   is not A04, or not the rule's answer, or the rule was worked out more
   than once;
4. (a change of site) after A12 is chosen while reads are queued, the
   selected remote is not the rule's answer for A12 (None does not count)
   or the rule was worked out more than once from the change on;
5. any Qt slot raised, or a span read was left unread;
6. (a window read that fails) in the plain case the window read of A01
   is tried more than once over the show's span reads, `give_up` is
   emitted more than once, or the read is not tried once more after
   A01's archive changed.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.tabs import crosspower  # noqa: E402
from mt_workbench.gui.tabs.crosspower import CrossPowerTab  # noqa: E402

SCRATCH = scratch_dir("crosspower_recommend_unit")
DAY = pd.Timestamp("2024-01-01T00:00:00Z")
SITES = [f"A{k:02d}" for k in range(1, 13)]
# the made spans: A01 four days; A02 and A03 ten hours of it; the rest the whole of it and a day more
SPANS = {"A01": (DAY, DAY + pd.Timedelta(days=4)),
         "A02": (DAY - pd.Timedelta(days=2), DAY + pd.Timedelta(hours=10)),
         "A03": (DAY + pd.Timedelta(hours=86), DAY + pd.Timedelta(days=6)),
         "D01": (DAY, DAY + pd.Timedelta(days=4)),
         "STK": (DAY, DAY + pd.Timedelta(days=5))}
for _k, _site in enumerate(SITES[3:]):
    SPANS[_site] = (DAY - pd.Timedelta(hours=_k + 1), DAY + pd.Timedelta(days=5))
SURVEY = {
    "name": "recommend_test",
    "instrument": "lemi423",
    "sample_rate": 1000,
    "data_root": str(SCRATCH / "no_drive"),
    "workspace": str(SCRATCH / "work"),
    "processing": {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0},
    "sites": {**{site: {"latitude": -31.0 - 0.01 * k, "longitude": 137.0} for k, site in enumerate(SITES)},
              "D01": {"latitude": -33.0, "longitude": 138.0, "remote": "A05"}},
}

failures: list[str] = []
SLOT_ERRORS: list[str] = []


def check(ok: bool, msg: str) -> bool:
    """Print a PASS/FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        failures.append(msg)
    return bool(ok)


def _record_slot_error(exc_type, exc, tb) -> None:
    """Record an exception raised inside a Qt slot (PySide6 prints it instead of raising)."""
    import traceback

    SLOT_ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.stderr.write(SLOT_ERRORS[-1])


sys.excepthook = _record_slot_error


def make_survey() -> Path:
    """Write the scratch survey, its placeholder archives and basemap.json; return survey.yaml."""
    mth5 = SCRATCH / "work" / "mth5"
    mth5.mkdir(parents=True, exist_ok=True)
    for site in [*SURVEY["sites"], "STK"]:
        (mth5 / f"{site}.h5").write_bytes(b"")
    (SCRATCH / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    survey_yaml = SCRATCH / "survey.yaml"
    survey_yaml.write_text(yaml.safe_dump(SURVEY, sort_keys=False), encoding="utf-8")
    return survey_yaml


def pump(app: QApplication, until, seconds: float = 20.0) -> bool:
    """Process Qt events until `until()` is true or `seconds` pass; return `until()`."""
    end = time.time() + seconds
    while not until() and time.time() < end:
        app.processEvents()
        time.sleep(0.005)
    return until()


def idle(tab) -> bool:
    """True when the tab's window bar has no span read queued or running."""
    return not tab.spans._queue and tab.spans._thread is None


def case(app, survey_yaml: Path, site: str, failing: str | None = None, switch_to: str | None = None,
         touch: bool = False) -> dict:
    """Open the survey with the tab hidden on `site`, show it, let the reads land; return what was seen.

    Args:
        app: The QApplication.
        survey_yaml (Path): The scratch survey.
        site (str): The site shown.
        failing (str | None): A site whose span read raises.
        switch_to (str | None): A site chosen after three reads of the show landed.
        touch (bool): Once idle, give the site's archive a new modification
            time and fill the window list again.

    Returns:
        dict: ``selected`` (the remote combo's data once idle), ``rule`` (the
        tab's rule once idle), ``first`` (the list's first item), ``worked``
        (calls of `State.recorded_sites` during the show, or from the change
        of site on), ``reads`` (span reads made), ``unread`` (sites never
        read) and ``landed`` ((site, reads made, queue length, remote
        shown) after each span read of the show), ``attempts`` (the window
        reads made during the show), ``gave`` (`give_up` emissions during the
        show) and ``after_touch`` (window reads made in all, after the
        archive changed, when `touch`).
    """
    state = State(REPO)
    reads = []

    def read(survey, name, archive, site_dir):
        time.sleep(0.01)
        reads.append(name)
        if name == failing:
            raise OSError(f"{name} is held by a writer")
        return SPANS[name]

    state.spans.read = read
    calls = [0]
    real = state.recorded_sites

    def recorded_sites():
        calls[0] += 1
        return real()

    state.recorded_sites = recorded_sites
    attempts: list[str] = []
    real_windows_for = crosspower._windows_for

    def windows_for(path, survey_name, station):
        attempts.append(station)
        return real_windows_for(path, survey_name, station)

    crosspower._windows_for = windows_for
    gave = [0]
    state.archive_lock.give_up.connect(lambda: gave.__setitem__(0, gave[0] + 1))
    tab = CrossPowerTab(state)
    landed = []  # (site, reads made, queue length, the remote shown) after each span read of the show

    def after_read():
        if tab.isVisible():
            landed.append((tab.site(), len(reads), len(tab.spans._queue), tab.remote_combo.currentData()))

    tab.spans.spans_changed.connect(after_read)  # after the tab's own slot, so it sees the remote the read left
    tab.resize(1200, 800)
    state.open_survey(survey_yaml)
    tab.reload()
    tab.select_site(site)
    pump(app, lambda: False, 0.1)
    calls[0] = 0
    tab.show()
    if switch_to:
        pump(app, lambda: len(reads) >= 3)
        calls[0] = 0
        tab.select_site(switch_to)
    pump(app, lambda: idle(tab))
    pump(app, lambda: False, 0.1)
    worked = calls[0]  # before the rule is asked here
    out = {"selected": tab.remote_combo.currentData(), "rule": tab._recommended(tab.site()),
           "first": tab.remote_combo.itemData(0), "worked": worked, "reads": len(reads),
           "unread": [s for s in state.archived_sites() if s != tab.site() and not tab.spans.known(s)],
           "count": tab.remote_combo.count(), "site": tab.site(), "landed": landed,
           "attempts": list(attempts), "gave": gave[0]}
    if touch:
        archive = state.archive_path(tab.site())
        stat = archive.stat()
        os.utime(archive, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000_000))
        tab._fill_windows()
        pump(app, lambda: tab._thread is None and len(attempts) > len(out["attempts"]))
        pump(app, lambda: False, 0.1)
        out["after_touch"] = list(attempts)
    crosspower._windows_for = real_windows_for
    tab.wait()
    tab.close()
    tab.deleteLater()
    pump(app, lambda: False, 0.05)
    return out


def main() -> int:
    """Run the four cases and return 1 on any failure."""
    print(__doc__.split("**This test fails if**")[1].rstrip())
    print()
    started = time.time()
    app = QApplication.instance() or QApplication(sys.argv)
    survey_yaml = make_survey()

    seen = case(app, survey_yaml, "A01", touch=True)
    print(f"   plain: {seen}")
    check(seen["selected"] == "A04" == seen["rule"] and seen["first"] != "A04",
          f"1 A01 selects {seen['selected']} (the rule: {seen['rule']}; first item {seen['first']})")
    check(seen["worked"] <= 1, f"1 the rule was worked out {seen['worked']} times during {seen['reads']} span reads")
    unread = list(seen["unread"])
    tried = seen["attempts"].count("A01")
    check(tried == 1 and seen["gave"] <= 1 and seen["after_touch"].count("A01") == 2,
          f"6 the failing window read of A01 was tried {tried} times during {seen['reads']} span reads (want 1), "
          f"give_up emitted {seen['gave']} times (want at most 1); tried {seen['after_touch'].count('A01')} times "
          f"in all once its archive changed (want 2)")

    seen = case(app, survey_yaml, "D01")
    print(f"   declared: {seen}")
    check(seen["selected"] == "A05", f"2 D01 selects its declared remote: {seen['selected']}")
    check(seen["worked"] == 0, f"2 the rule was worked out {seen['worked']} times during {seen['reads']} span reads")
    unread += seen["unread"]

    seen = case(app, survey_yaml, "A01", switch_to="D01")
    print(f"   declared, chosen while reads are queued: {seen}")
    queued = [(n, shown) for site, n, queue, shown in seen["landed"] if site == "D01" and queue]
    other = [(n, shown) for n, shown in queued if shown != "A05"]
    check(seen["site"] == "D01" and bool(queued) and not other and seen["selected"] == "A05",
          f"2 D01 chosen after A01 shows A05 at each of {len(queued)} reads that landed with others queued "
          f"(another remote at {other[:3]}; at the end {seen['selected']})")
    unread += seen["unread"]

    seen = case(app, survey_yaml, "A01", failing="STK")
    print(f"   failing last read: {seen}")
    check(seen["selected"] == "A04" == seen["rule"],
          f"3 with STK failing last A01 selects {seen['selected']} (the rule: {seen['rule']})")
    check(seen["worked"] <= 1, f"3 the rule was worked out {seen['worked']} times during {seen['reads']} span reads")
    unread += seen["unread"]

    seen = case(app, survey_yaml, "A01", switch_to="A12")
    print(f"   change of site: {seen}")
    check(seen["site"] == "A12" and seen["selected"] is not None and seen["selected"] == seen["rule"],
          f"4 A12 selects {seen['selected']} (the rule: {seen['rule']})")
    check(seen["worked"] <= 1, f"4 the rule was worked out {seen['worked']} times from the change on")
    unread += seen["unread"]

    check(not SLOT_ERRORS and not unread, f"5 no Qt slot raised ({len(SLOT_ERRORS)}); unread spans: {unread}")
    print(f"\n   mt_workbench from {mt_workbench.__file__}")
    if failures:
        print(f"\nFAIL  crosspower_recommend_unit ({len(failures)} failure(s))")
        for msg in failures:
            print("  " + msg)
        return 1
    print(f"\nPASS  crosspower_recommend_unit ({time.time() - started:.0f} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
