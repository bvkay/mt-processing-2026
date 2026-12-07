# -*- coding: utf-8 -*-
"""
Unit test for the Process tab's station and remote lists following an archive built in the session (run headless)

A scratch Phoenix survey at 150 Hz declares E7 and RR (synthetic
recordings, `phoenix_files_unit.write_recording`), E7's remote RR, and
their burst sites E7H and RRH (24 kHz), which have no archive when the
survey is opened. A `ProcessTab` on a `State` with the survey open is
driven offscreen; an archive "built" is an empty file put in the
workspace's mth5 folder, announced with `State.archive_changed` as the Time
Series tab's Build MTH5 announces it when its job ends.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/process_lists_follow_archive_unit.py

:license: MIT

**This test fails if**
  - with E7 / RR chosen, E7H's archive appearing does not put E7H in the
    station list (labelled "E7H  (bursts of E7, 24000 Hz)"), or changes the
    station or the remote chosen;
  - with E7H then chosen, RRH's archive appearing does not put RRH in the
    remote list, or changes the station, or drops a remote chosen before
    that is still offered;
  - while a job builds E7H's archive (`JobRunner.ingesting` names E7H, so
    `State.has_archive` answers False), the signal of the job's start takes
    E7H out of the station list or changes the station; or after the job
    ends E7H is not listed and chosen;
  - RRH's archive deleted and announced leaves RRH in the remote list or
    chosen, or changes the station;
  - any Qt slot raised.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.tabs.process import ProcessTab  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import phoenix_files_unit  # noqa: E402

SCRATCH = scratch_dir("process_lists_follow_archive_unit")
SLOT_ERRORS: list[str] = []


def _record_slot_error(exc_type, exc, tb) -> None:
    """Record an exception raised inside a Qt slot."""
    import traceback

    SLOT_ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.stderr.write(SLOT_ERRORS[-1])


sys.excepthook = _record_slot_error


def phoenix_survey() -> Path:
    """Write the scratch survey: E7 and RR recorded, E7H and RRH burst sites with no archive yet."""
    root = SCRATCH / "phx"
    shutil.rmtree(root, ignore_errors=True)
    for site, key in (("E7", "MTU5"), ("RR", "MTU8")):
        receiver, model, mapping = phoenix_files_unit.RECEIVERS[key]
        phoenix_files_unit.write_recording(root / "raw" / site, receiver, model, mapping)
    (root / "work" / "mth5").mkdir(parents=True)
    (root / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    config = {"name": "lists_follow", "instrument": "phoenix", "sample_rate": 150,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "defaults": {"dipole_length_ex": 0.0, "dipole_length_ey": 0.0, "calibration_dir": "sensors",
                           "channels": ["ex", "ey", "hx", "hy"]},
              "sites": {"E7": {"start": "2020-11-05T22:45:00Z", "end": "2020-11-06T01:00:00Z", "remote": "RR"},
                        "RR": {"start": "2020-11-05T22:45:00Z", "end": "2020-11-06T01:00:00Z"},
                        "E7H": {"bursts_of": "E7", "sample_rate": 24000.0},
                        "RRH": {"bursts_of": "RR", "sample_rate": 24000.0}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def pump(app, seconds: float = 0.1) -> None:
    """Process Qt events for `seconds`."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def items(combo) -> list[tuple[str, str]]:
    """Return a combo box's (text, data) pairs."""
    return [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    app = QApplication.instance() or QApplication(sys.argv)
    survey_yaml = phoenix_survey()
    mth5 = survey_yaml.parent / "work" / "mth5"
    state = State()
    state.open_survey(survey_yaml, fetch_basemap=False)
    tab = ProcessTab(state)
    tab.reload()
    station, remote = tab.station_combo, tab.remote_combo
    station.setCurrentIndex(station.findData("E7"))
    remote.setCurrentIndex(remote.findData("RR"))
    pump(app)
    names = [n for _t, n in items(station)]
    check("at the open, E7H (no archive) is not a station", "E7H" not in names, f"{names}")

    (mth5 / "E7H.h5").write_bytes(b"")
    state.archive_changed.emit("E7H")
    pump(app)
    listed = dict((n, t) for t, n in items(station))
    check("E7H's archive built: E7H is a station, labelled by its kind",
          listed.get("E7H") == "E7H  (bursts of E7, 24000 Hz)", f"{listed}")
    check("E7H's archive built: the station and remote chosen are kept",
          (station.currentData(), remote.currentData()) == ("E7", "RR"),
          f"{station.currentData()} / {remote.currentData()}")

    station.setCurrentIndex(station.findData("E7H"))
    pump(app)
    before = remote.currentData()
    offered_before = [n for _t, n in items(remote)]
    (mth5 / "RRH.h5").write_bytes(b"")
    state.archive_changed.emit("RRH")
    pump(app)
    offered = [n for _t, n in items(remote)]
    check("RRH's archive built: RRH is offered as E7H's remote", "RRH" in offered,
          f"before {offered_before}, after {offered}")
    check("RRH's archive built: the station is kept, a remote chosen before and still offered is kept",
          station.currentData() == "E7H" and (before not in offered or remote.currentData() == before),
          f"station {station.currentData()}, remote {before} -> {remote.currentData()}")

    real_ingesting = tab.runner.ingesting
    tab.runner.ingesting = lambda: "E7H"  # a Build MTH5 job of E7H runs: E7H has no archive meanwhile
    try:
        state.archive_changed.emit("E7H")
        pump(app)
        names = [n for _t, n in items(station)]
        check("a job building E7H starts: E7H stays listed and chosen",
              "E7H" in names and station.currentData() == "E7H", f"{names}, station {station.currentData()}")
    finally:
        tab.runner.ingesting = real_ingesting
    state.archive_changed.emit("E7H")  # the job ended
    pump(app)
    check("the job ended: E7H listed and chosen", station.currentData() == "E7H"
          and "E7H" in [n for _t, n in items(station)], f"station {station.currentData()}")

    (mth5 / "RRH.h5").unlink()
    state.archive_changed.emit("RRH")
    pump(app)
    offered = [n for _t, n in items(remote)]
    check("RRH's archive deleted: RRH no longer offered nor chosen, the station kept",
          "RRH" not in offered and remote.currentData() != "RRH" and station.currentData() == "E7H",
          f"offered {offered}, remote {remote.currentData()}, station {station.currentData()}")

    check("no Qt slot raised", not SLOT_ERRORS, f"{len(SLOT_ERRORS)} error(s)")
    tab.window_bar.wait_for_read()
    tab.stack_builder.wait()
    state.masks_reader.wait()
    pump(app, 0.2)
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  process_lists_follow_archive_unit: {len(failed)} check(s)" if failed
          else "PASS  process_lists_follow_archive_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
