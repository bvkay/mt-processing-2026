# -*- coding: utf-8 -*-
"""
Unit test for scripts/ingest_site.py --start and --end

A scratch LEMI-423 survey holds S01, three contiguous synthetic B423 files
of 4 s at 1000 Hz (`mtio_fork_unit._write_b423`), and S02, one file; a
scratch Phoenix survey holds MTU8, a synthetic recording with burst files
(`phoenix_files_unit.write_recording`), and its burst site MTU8H. The
LEMI-423 case runs the script for real in a process of its own; the batch
and Phoenix cases load the script in this process with `ingest_site`
replaced by a recorder, so no Phoenix calibration is needed.

Usage:
    python tests/ingest_site_window_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - `S01 --raw --start <second file's start> --end <third file's start>`
    does not exit 0 with an archive of exactly the second file's 4000
    samples per channel, starting at the second file's epoch, where the
    same call without the two flags gives 12000; or its "ingesting" line
    does not name the window;
  - a batch `S01 S02 --raw --start T0 --end T1` (in this process) does not
    hand each site's `ingest_site` call `start` and `end` as given;
  - `MTU8H --raw --start 2020-11-05T23:00+10:30` does not hand
    `ingest_site` the burst site with start 2020-11-05T12:30:00 (UTC) and no
    end;
  - a time that does not read as one, a start not before the end, or a
    window given with --variant, is not refused with exit 2 before any
    archive is opened;
  - the help of --start does not say what it is for: a burst site's bursts
    by the hour or the day.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import h5py
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts"), str(REPO / "tests")]

from _scratch import scratch_dir  # noqa: E402
from mtio_fork_unit import _write_b423  # noqa: E402
import phoenix_files_unit  # noqa: E402

SCRATCH = scratch_dir("ingest_site_window_unit")
SCRIPT = REPO / "scripts" / "ingest_site.py"
EPOCH = 1624510579
FILE_S = 4


def lemi_survey() -> Path:
    root = SCRATCH / "lemi"
    shutil.rmtree(root, ignore_errors=True)
    for k in range(3):
        _write_b423(root / "raw" / "S01" / f"{EPOCH + k * FILE_S}.B423", epoch=EPOCH + k * FILE_S, n=FILE_S * 1000)
    _write_b423(root / "raw" / "S02" / f"{EPOCH}.B423", epoch=EPOCH, n=FILE_S * 1000)
    config = {"name": "window", "instrument": "lemi423", "sample_rate": 1000,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "defaults": {"channels": ["ex", "ey", "hx", "hy"], "dipole_length_ex": 50.0,
                           "dipole_length_ey": 50.0, "azimuth_ex": 0.0, "azimuth_ey": 90.0},
              "sites": {"S01": {}, "S02": {}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def phoenix_survey() -> Path:
    root = SCRATCH / "phoenix"
    shutil.rmtree(root, ignore_errors=True)
    receiver, model, mapping = phoenix_files_unit.RECEIVERS["MTU8"]
    phoenix_files_unit.write_recording(root / "raw" / "MTU8", receiver, model, mapping)
    config = {"name": "window_phx", "instrument": "phoenix", "sample_rate": 150,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "defaults": {"dipole_length_ex": 0.0, "dipole_length_ey": 0.0, "calibration_dir": "sensors"},
              "sites": {"MTU8": {}, "MTU8H": {"bursts_of": "MTU8", "sample_rate": 24000.0}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def samples(path: Path) -> tuple[int, str]:
    """Return the ex samples of every run of an archive and the first run's start."""
    n, starts = 0, []

    def visit(name, obj):
        nonlocal n
        if isinstance(obj, h5py.Dataset) and name.endswith("/ex"):
            n += obj.shape[0]
            starts.append(str(obj.parent.attrs.get("time_period.start", "")))
    with h5py.File(path, "r") as handle:
        handle.visititems(visit)
    return n, min(starts) if starts else ""


def run(*args) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=900)


def iso(epoch: int) -> str:
    return pd.Timestamp(epoch, unit="s").isoformat()


def call(script, argv) -> int:
    """Run the script's main in this process, its output dropped; return its exit code (2 for a refusal)."""
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            return script.main(argv)
        except SystemExit as exc:
            return exc.code


def recorder(script):
    """Replace the script's ingest_site and level read-back by recorders; return the list of calls."""
    calls = []

    def fake(survey, site, **kw):
        calls.append((site, kw.get("start"), kw.get("end")))
        out = survey.workspace / "mth5" / f"{site}.h5"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"")
        return out
    script.ingest_site = fake
    script.recorded_levels = lambda path, survey_name, site: {}
    return calls


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    survey_yaml = lemi_survey()
    whole = run(survey_yaml, "S01", "--raw")
    archive = survey_yaml.parent / "work" / "mth5" / "S01.h5"
    n_whole = samples(archive)[0] if whole.returncode == 0 and archive.exists() else None
    t0, t1 = iso(EPOCH + FILE_S), iso(EPOCH + 2 * FILE_S)
    cut = run(survey_yaml, "S01", "--raw", "--force", "--start", t0, "--end", t1)
    n_cut, first = samples(archive) if cut.returncode == 0 and archive.exists() else (None, "")
    ingesting = next((line for line in cut.stdout.splitlines() if line.startswith("ingesting ")), "")
    check("S01 whole: 12000 samples per channel", n_whole == 3 * FILE_S * 1000,
          f"exit {whole.returncode}, samples {n_whole} {whole.stderr.strip()[-300:]}")
    check("S01 --start/--end on the second file: its 4000 samples, from its epoch",
          n_cut == FILE_S * 1000 and first.startswith(pd.Timestamp(EPOCH + FILE_S, unit="s").strftime("%Y-%m-%dT%H:%M:%S")),
          f"exit {cut.returncode}, samples {n_cut}, first run start {first!r} {cut.stderr.strip()[-300:]}")
    check("the ingesting line names the window", f"from {t0} to {t1} UTC" in ingesting, repr(ingesting))

    script = importlib.import_module("ingest_site")
    calls = recorder(script)
    code = call(script, [str(survey_yaml), "S01", "S02", "--raw", "--force", "--start", t0, "--end", t1])
    check("a batch hands each site start and end", code == 0 and calls == [("S01", t0, t1), ("S02", t0, t1)],
          f"exit {code}, calls {calls}")

    phx = phoenix_survey()
    calls.clear()
    code = call(script, [str(phx), "MTU8H", "--raw", "--start", "2020-11-05T23:00+10:30"])
    check("the burst site MTU8H gets start 2020-11-05T12:30:00 UTC and no end",
          code == 0 and calls == [("MTU8H", "2020-11-05T12:30:00", None)], f"exit {code}, calls {calls}")

    for argv, what in (([str(survey_yaml), "S02", "--raw", "--start", "not a time"], "a time that does not read"),
                       ([str(survey_yaml), "S02", "--raw", "--start", t1, "--end", t0], "start after end"),
                       ([str(survey_yaml), "S02", "--variant", "--start", t0], "--variant with a window")):
        calls.clear()
        code = call(script, argv)
        check(f"refused with exit 2: {what}", code == 2 and not calls, f"exit {code}, calls {calls}")

    text = script.build_parser().format_help()
    flat = " ".join(text.split())
    check("--start's help says what it is for", "burst site" in flat and "an hour or a day" in flat,
          flat[flat.find("--start"):flat.find("--start") + 260])
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  ingest_site_window_unit: {len(failed)} check(s): {failed}" if failed else
          "PASS  ingest_site_window_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
