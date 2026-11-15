# -*- coding: utf-8 -*-
"""
Unit test for the runs kept on disk, `<workspace>/mth5/runs_index.json` (mt_workbench.gui.runs_index)

Writes three 1 Hz archives into the test's scratch folder (S1, S2, S3, as
`mt_workbench.ingest.ingest_site` lays them out, two runs each, a dc record
in S1's first run comment). A first process reads them through
`availability_model.RunsCache` and saves the folder's records; each later
step runs in a new process (this file run with an argument), which counts
h5py.File opens by wrapping its constructor. Then the archives are changed:
S1's modification time alone (os.utime), S2's size alone (an attribute
written with h5py, the old modification time put back), S3 both (an
attribute written with h5py). Then the file is replaced by one of another
version, by random bytes, by its first half, and by a JSON file of another
layout, and by two JSON files nested 100,000 deep (at the top, and inside
the list of records). Last, a folder where the file cannot be written (a
directory named runs_index.json in its place) opened in an
`AvailabilityChart`.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/runs_index_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. in a new process, after `load_kept`, `RunsCache.get` of an unchanged
   archive answers None, opens a file, or answers other than a fresh
   `read_runs` of it (runs as tuples, dc verdicts);
2. in a new process after the changes, `get` answers for S1 (time
   changed), S2 (size changed) or S3 (both), or `read` of them opens no
   file or answers other than a fresh `read_runs`;
3. a file of another version, of random bytes, cut in half, or of another
   JSON layout gives `load_kept` any record, or the next save does not
   replace it with a file that loads every record;
4. with the file's place taken by a directory, the save raises, the chart's
   reads do not all land with their runs, a Qt slot raises, or no line
   saying the file was not written reaches the log;
5. a mutant `RunsCache.kept` that matches a record on the path alone
   passes clause 2 (so clause 2 can tell a changed archive);
6. a file nested 100,000 deep, at the top or inside the list of records,
   makes `load_kept` raise or give any record, leaves no line in the log
   saying the file is not used, or is not replaced by the next save with
   a file that loads every record.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

import h5py  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench.gui import availability_model as am  # noqa: E402

try:
    from mt_workbench.gui import runs_index  # noqa: E402
except ImportError:  # the code before this module
    runs_index = None

SCRATCH = scratch_dir("runs_index_unit")
WORK = SCRATCH / "work"
MTH5_DIR = WORK / "mth5"
SURVEY = "SYNTH"
SITES = ("S1", "S2", "S3")
T0 = pd.Timestamp("2024-03-01T00:00:00", tz="UTC")
NOTE = ("dc level (median counts, rail %): hx +1.000e+05 0.00 ok, hy +2.000e+05 0.00 ok, "
        "ex +1.600e+09 0.00 open input?, ey +3.000e+07 0.00 ok")
failures: list[str] = []


class Named:
    """A stand-in survey: `RunsCache` keys its records on the survey's name alone."""

    name = SURVEY


def check(clause: int, ok: bool, msg: str) -> None:
    """Print a PASS/FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + f"{clause}. {msg}")
    if not ok:
        failures.append(f"{clause}. {msg}")


def write_site(site: str, k: int) -> Path:
    """Write one 1 Hz archive with two runs of hx hy ex ey; return its path."""
    from mth5.mth5 import MTH5
    from mth5.timeseries import ChannelTS, RunTS

    path = MTH5_DIR / f"{site}.h5"
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(k)
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        station = m.add_station(site, survey=SURVEY)
        for i, (hour, n) in enumerate(((k, 3600), (k + 2, 7200)), 1):
            start = (T0 + pd.Timedelta(hours=hour)).tz_localize(None).isoformat()
            chans = [ChannelTS(channel_type="magnetic" if c[0] == "h" else "electric",
                               data=rng.integers(-1000, 1000, n).astype("int32"),
                               channel_metadata={"magnetic" if c[0] == "h" else "electric": {
                                   "component": c, "sample_rate": 1.0, "time_period.start": start}})
                     for c in ("hx", "hy", "ex", "ey")]
            meta = {"id": f"sr1_{i:04d}", "sample_rate": 1.0}
            if site == "S1" and i == 1:
                meta["comments"] = NOTE
            run = RunTS(chans, run_metadata=meta, station_metadata={"id": site})
            station.add_run(f"sr1_{i:04d}").from_runts(run)
    finally:
        m.close_mth5()
    return path


# ------------------------------------------------------------- the steps, each in its own process


def counted_opens():
    """Wrap h5py.File's constructor; return the list it appends each opened path to."""
    opens: list[str] = []
    init = h5py.File.__init__

    def counting(self, name, *args, **kwargs):
        if isinstance(name, (str, os.PathLike)):
            opens.append(str(name))
        init(self, name, *args, **kwargs)

    h5py.File.__init__ = counting
    return opens


def step_fill() -> dict:
    """Read the three archives and save the folder's records."""
    cache = am.RunsCache()
    for site in SITES:
        cache.read(Named, site, MTH5_DIR / f"{site}.h5")
    if runs_index is None:
        return {"saved": False}
    records = cache.kept_records(MTH5_DIR)
    runs_index.save(MTH5_DIR, records)
    return {"saved": records is not None and runs_index.index_path(MTH5_DIR).is_file()}


def step_answer() -> dict:
    """Load the file in a new cache; answer each site with `get`, counting opens; then fresh reads."""
    cache = am.RunsCache()
    taken = cache.load_kept(MTH5_DIR) if hasattr(cache, "load_kept") else None
    opens = counted_opens()
    out = {"taken": taken, "sites": {}}
    for site in SITES:
        path = MTH5_DIR / f"{site}.h5"
        opens.clear()
        kept = cache.get(Named, site, path)
        get_opens = len(opens)
        opens.clear()
        if kept is None:
            read = cache.read(Named, site, path)
            read_opens = len(opens)
        else:
            read, read_opens = kept, 0
        fresh = am.read_runs(path, site, SURVEY)
        out["sites"][site] = {"kept": kept is not None, "get_opens": get_opens, "read_opens": read_opens,
                              "equal": read == fresh}
    return out


def step_load() -> dict:
    """Load the file in a new cache; return how many records it gave and the log lines saying it is not used."""
    from loguru import logger

    said: list[str] = []
    logger.add(lambda message: said.append(str(message)), level="INFO")
    cache = am.RunsCache()
    taken = cache.load_kept(MTH5_DIR) if hasattr(cache, "load_kept") else None
    return {"taken": taken, "said": sum("not used" in line for line in said)}


def step_answer_mutant() -> dict:
    """`step_answer` with a mutant `RunsCache.kept` that matches a record on the path alone."""
    def kept(self, survey, site, stamp):
        record = self._runs.get((survey.name, site))
        return record[1] if stamp is not None and record is not None and record[0][0] == stamp[0] else None

    am.RunsCache.kept = kept
    return step_answer()


STEPS = {"fill": step_fill, "answer": step_answer, "load": step_load, "answer_mutant": step_answer_mutant}


def in_new_process(step: str) -> dict:
    """Run one step in a new process (this file with the step's name); return its JSON answer."""
    run = subprocess.run([sys.executable, __file__, step], capture_output=True, text=True, cwd=REPO)
    lines = [line for line in run.stdout.splitlines() if line.startswith("ANSWER ")]
    if run.returncode != 0 or not lines:
        print(run.stdout[-2000:], run.stderr[-3000:])
        return {"error": f"exit {run.returncode}"}
    return json.loads(lines[-1][len("ANSWER "):])


# ------------------------------------------------------------- the clauses


def change_archives() -> None:
    """S1: time alone; S2: size alone (old time put back); S3: both."""
    s1, s2, s3 = (MTH5_DIR / f"{s}.h5" for s in SITES)
    status = s1.stat()
    os.utime(s1, ns=(status.st_atime_ns, status.st_mtime_ns + 5_000_000_000))
    status = s2.stat()
    with h5py.File(s2, "r+") as f:
        f.attrs["note"] = "x" * 4000
    os.utime(s2, ns=(status.st_atime_ns, status.st_mtime_ns))
    time.sleep(0.05)
    with h5py.File(s3, "r+") as f:
        f.attrs["note"] = "y" * 4000


def chart_case(app) -> None:
    """Clause 4: the chart over a folder where runs_index.json cannot be written."""
    from loguru import logger
    from mt_workbench.gui import availability
    from mt_workbench.gui.app import State

    folder = SCRATCH / "blocked"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(WORK, folder / "work")
    blocked = folder / "work" / "mth5" / "runs_index.json"
    if blocked.exists():
        blocked.unlink()
    blocked.mkdir()
    (folder / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    doc = {"name": SURVEY, "instrument": "lemi424", "sample_rate": 1, "timezone": "UTC",
           "data_root": str(folder / "no_drive"), "workspace": str(folder / "work"),
           "processing": {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0},
           "sites": {s: {} for s in SITES}}
    survey_yaml = folder / "survey.yaml"
    survey_yaml.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    lines: list[str] = []
    sink = logger.add(lambda message: lines.append(str(message)), level="INFO")
    errors: list[str] = []
    sys.excepthook = lambda *exc: errors.append("".join(traceback.format_exception(*exc)))
    state = State(REPO)
    chart = availability.AvailabilityChart(state)
    raised = None
    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        chart.reload()
        end = time.time() + 30
        started = False
        while time.time() < end:
            app.processEvents()
            started = started or chart.reads_pending() > 0
            if started and chart.reads_pending() == 0 and not chart._dirty:
                break
            time.sleep(0.01)
        for _ in range(30):
            app.processEvents()
            time.sleep(0.01)
        rows = chart.rows()
    except Exception as exc:  # noqa: BLE001
        raised, rows = f"{type(exc).__name__}: {exc}", []
    finally:
        try:
            chart.wait()
        except Exception as exc:  # noqa: BLE001
            raised = raised or f"wait: {type(exc).__name__}: {exc}"
        chart.close()
        app.processEvents()
        logger.remove(sink)
    with_runs = sum(r.runs is not None and bool(r.runs["all"]) for r in rows)
    said = [line for line in lines if "runs_index.json" in line and "not written" in line]
    check(4, raised is None and with_runs == 3 and not errors and bool(said),
          f"blocked folder: raised {raised}; rows with runs {with_runs} of 3; {len(errors)} slot errors; "
          f"log lines saying not written: {len(said)} ({said[:1]})")


def main() -> int:
    """Build the archives and run the steps; return 0 on success."""
    print(f"mt_workbench imported from {mt_workbench.__file__}")
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    from loguru import logger
    logger.remove()
    shutil.rmtree(SCRATCH, ignore_errors=True)
    SCRATCH.mkdir(parents=True)
    for k, site in enumerate(SITES):
        write_site(site, k + 1)

    filled = in_new_process("fill")
    answer = in_new_process("answer")
    sites = answer.get("sites", {})
    for site in SITES:
        s = sites.get(site, {})
        check(1, bool(filled.get("saved")) and s.get("kept") is True and s.get("get_opens") == 0
              and s.get("equal") is True,
              f"{site}, unchanged, new process: saved {filled.get('saved')}, records taken {answer.get('taken')}, "
              f"answered from the file {s.get('kept')}, opens {s.get('get_opens')} (want 0), equal to a fresh "
              f"read {s.get('equal')}")

    change_archives()
    answer = in_new_process("answer")
    sites = answer.get("sites", {})
    for site, what in zip(SITES, ("time", "size", "time and size")):
        s = sites.get(site, {})
        check(2, s.get("kept") is False and (s.get("read_opens") or 0) > 0 and s.get("equal") is True,
              f"{site}, {what} changed, new process: answered from the file {s.get('kept')} (want False), read "
              f"again with {s.get('read_opens')} opens, equal to a fresh read {s.get('equal')}")

    mutant = in_new_process("answer_mutant").get("sites", {})
    answered = [site for site in SITES if mutant.get(site, {}).get("kept")]
    check(5, len(answered) == 3,
          f"the mutant matching on the path alone answers the changed archives {answered} from the file "
          f"(want all three, so clause 2 fails on it)")

    index = MTH5_DIR / "runs_index.json"
    in_new_process("fill")
    good = index.read_bytes() if index.is_file() else b""
    doc = json.loads(good) if good else {}
    other = dict(doc, version="0" * 64)
    bad_files = {"another version": json.dumps(other).encode(), "random bytes": os.urandom(4096),
                 "cut in half": good[: len(good) // 2], "another layout": b'{"products": {"S1": {}}}'}
    for case, data in bad_files.items():
        index.write_bytes(data)
        loaded = in_new_process("load")
        in_new_process("fill")
        again = in_new_process("load")
        check(3, loaded.get("taken") == 0 and again.get("taken") == 3,
              f"file of {case}: records taken {loaded.get('taken')} (want 0); after the next save "
              f"{again.get('taken')} (want 3)")
    deep = 100_000
    nested = {"at the top": "[" * deep + "]" * deep,
              "inside the records": json.dumps(dict(doc, records=["@"])).replace('"@"', "[" * deep + "]" * deep)}
    for case, data in nested.items():
        index.write_text(data, encoding="utf-8")
        loaded = in_new_process("load")
        in_new_process("fill")
        again = in_new_process("load")
        check(6, loaded.get("taken") == 0 and (loaded.get("said") or 0) >= 1 and again.get("taken") == 3,
              f"file nested {deep:,} deep {case}: records taken {loaded.get('taken')} (want 0; "
              f"{loaded.get('error', 'no raise')}); log lines saying not used {loaded.get('said')} (want 1); after "
              f"the next save {again.get('taken')} (want 3)")

    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    chart_case(app)
    print()
    if failures:
        print(f"{len(failures)} FAILED:")
        for line in failures:
            print("  " + line)
        return 1
    print("PASS  runs_index_unit")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in STEPS:
        from loguru import logger
        logger.remove()
        result = STEPS[sys.argv[1]]()
        print("ANSWER " + json.dumps(result))
        sys.exit(0)
    sys.exit(main())
