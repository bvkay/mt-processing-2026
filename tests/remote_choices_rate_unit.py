# -*- coding: utf-8 -*-
"""
Unit test for the remotes offered to a burst site, a recorded site and a derived 1 Hz site (run headless)

A scratch LEMI-423 survey at 1000 Hz declares S01, S02 (raw folders), S03
(archive only), the derived site S01L (1 Hz), the burst sites S01H, S02H
and S03H (24 kHz), an observatory OBS (1 Hz); a stack archive STK_X and a raw folder U01 are not
declared. Archives are empty files. The remote boxes of the Process tab
(station chosen) and of the Coherence tab (the station of the selection)
are read back, and `State.remote_choices` is compared with the list as it
was before (`old_remote_choices`, its body kept below).

Usage:
    QT_QPA_PLATFORM=offscreen python tests/remote_choices_rate_unit.py

:license: MIT

**This test fails if**, in either tab's remote box or in
`State.remote_choices`,
  - the burst site S01H is offered anything but S02H and S03H (the other
    burst sites, at its 24 kHz): a recorded site (1000 Hz), the 1 Hz sites
    or the stack offered, or either burst site not;
  - the recorded site S01, or the derived site S01L (1 Hz), is offered
    other than the old list less the burst sites, labels included: a burst
    site offered, or anything else lost (for S01: S01L and OBS, at 1 Hz,
    stay offered, as their refusal names the derived site to use);
  - the Coherence tab with no selection does not offer the old list for
    no site, with "(none)" first.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.tabs.coherence import CoherenceTab  # noqa: E402
from mt_workbench.gui.tabs.process import ProcessTab  # noqa: E402
from _scratch import scratch_dir  # noqa: E402

SCRATCH = scratch_dir("remote_choices_rate_unit")
SITES = {
    "S01": {}, "S02": {}, "S03": {},
    "S01L": {"derived_from": "S01", "sample_rate": 1.0},
    "S01H": {"bursts_of": "S01", "sample_rate": 24000.0},
    "S03H": {"bursts_of": "S03", "sample_rate": 24000.0},
    "S02H": {"bursts_of": "S02", "sample_rate": 24000.0},
    "OBS": {"instrument": "intermagnet", "latitude": -30.0, "longitude": 139.0},
}
RAW = ("S01", "S02", "U01")
ARCHIVES = ("S01", "S03", "S01L", "S01H", "S03H", "S02H", "OBS", "STK_X")
BURSTS = {"S01H", "S03H", "S02H"}


def old_remote_choices(state, site):
    """`State.remote_choices` as at 56be79d."""
    out = [(n, n) for n in sorted(state.raw_sites()) if n != site]
    out += [(f"{n}  ({state.archive_kind(n)})", n) for n in state.stacked_remotes() if n != site]
    return out


def make_survey() -> Path:
    root = SCRATCH / "survey"
    shutil.rmtree(root, ignore_errors=True)
    for name in RAW:
        (root / "raw" / name).mkdir(parents=True)
        (root / "raw" / name / "1689097421.B423").write_bytes(b"")
    (root / "work" / "mth5").mkdir(parents=True)
    (root / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    for name in ARCHIVES:
        (root / "work" / "mth5" / f"{name}.h5").write_bytes(b"")
    config = {"name": "remote_rates", "instrument": "lemi423", "sample_rate": 1000,
              "data_root": str(root / "raw"), "workspace": str(root / "work"), "sites": SITES}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def items(combo) -> list[tuple[str, str]]:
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
    state = State()
    state.open_survey(make_survey(), fetch_basemap=False)
    process, coherence = ProcessTab(state), CoherenceTab(state)
    process.reload()
    coherence.reload()
    t0 = pd.Timestamp("2023-07-11 00:00:00+00:00")
    wanted = {
        "S01H": [p for p in old_remote_choices(state, "S01H") if p[1] in ("S02H", "S03H")],
        "S01": [p for p in old_remote_choices(state, "S01") if p[1] not in BURSTS],
        "S01L": [p for p in old_remote_choices(state, "S01L") if p[1] not in BURSTS],
    }
    for station, want in wanted.items():
        process.station_combo.setCurrentIndex(process.station_combo.findData(station))
        state.selection = (station, t0, t0 + pd.Timedelta(hours=2))  # what a click in the tree sets, with no QC
        state.selection_changed.emit(state.selection)
        app.processEvents()
        got = {"State.remote_choices": state.remote_choices(station), "Process tab": items(process.remote_combo),
               "Coherence tab": items(coherence.remote_combo)[1:]}
        for where, offered in got.items():
            check(f"{station}: {where} offers {[n for _d, n in want]}", offered == want, f"{offered}")
    for name in ("S01L", "OBS"):
        check(f"S01 still offered {name} (1 Hz)", name in [n for _d, n in state.remote_choices("S01")], "")
    state.selection = None
    state.selection_changed.emit(None)
    app.processEvents()
    none = items(coherence.remote_combo)
    check("Coherence tab, no selection: (none), then the old list for no site",
          none == [("(none)", None)] + old_remote_choices(state, None), f"{none}")
    process.window_bar.wait_for_read()
    process.stack_builder.wait()
    state.masks_reader.wait()
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  remote_choices_rate_unit: {len(failed)} check(s)" if failed else "PASS  remote_choices_rate_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
