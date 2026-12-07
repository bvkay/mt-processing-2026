# -*- coding: utf-8 -*-
"""
Unit test for scripts/process_rr.py showing a repeated warning once, with its count at the end

scripts/process_rr.py is imported (mth5, mt_metadata and aurora install
their log handler on import), then its `warn_once` is called with a
StringIO as the sink, as the script calls it with standard output. A
coil-style response table of mt_metadata (`FrequencyResponseTableFilter`,
table up to 10240 Hz) is evaluated 4800 times at 11812.5 Hz and 3 times
at 0.5 Hz, so mt_metadata itself logs "Extrapolating frequencies larger
(11812.5 Hz) than table frequencies (10240.0 Hz)." 4800 times and the
"smaller" warning 3 times; the test logs one warning of its own once, an
info line three times and an error line twice; then `report` is called as
the script calls it when the run ends.

Usage:
    python tests/process_rr_warn_once_unit.py

:license: MIT

**This test fails if**
  - the "larger" warning appears other than once before the report, or the
    report does not give it once more with "repeated 4799 more times";
  - the "smaller" warning does not appear once with "repeated 2 more
    times" at the end;
  - the test's own warning (logged once) does not appear once, or is
    reported as repeated;
  - the info line does not appear three times or the error line twice
    (only warnings are shown once);
  - a line of the handler does not carry the libraries' format
    ("| INFO | ... | line: N | ...");
  - process_rr has no `warn_once` (the code before: the 4800 lines all
    pass).
"""

from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src")]

LARGER = "Extrapolating frequencies larger (11812.5 Hz) than table frequencies (10240.0 Hz)."
SMALLER = "Extrapolating frequencies smaller (0.5 Hz) than table frequencies (1.0 Hz)."
OWN = "a warning of the test's own, logged once"


def load_process_rr():
    """Import scripts/process_rr.py as a module (its libraries install their handler on import)."""
    spec = importlib.util.spec_from_file_location("process_rr", REPO / "scripts" / "process_rr.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    rr = load_process_rr()
    from loguru import logger
    from mt_metadata.timeseries.filters import FrequencyResponseTableFilter

    sink = io.StringIO()
    setup = getattr(rr, "warn_once", None)
    if setup is None:
        logger.configure(handlers=[{"sink": sink, "level": "INFO", "format": "{level} | {message}"}])
        once = None
    else:
        once = setup(sink)
    table = FrequencyResponseTableFilter(frequencies=[1.0, 100.0, 10240.0], amplitudes=[1, 1, 1], phases=[0, 0, 0])
    for _ in range(4800):
        table.complex_response(np.array([100.0, 11812.5]))
    for _ in range(3):
        table.complex_response(np.array([0.5, 100.0]))
    logger.warning(OWN)
    for _ in range(3):
        logger.info("an info line")
    for _ in range(2):
        logger.error("an error line")
    before = sink.getvalue().splitlines()
    if once is not None:
        once.report()
    lines = sink.getvalue().splitlines()
    after = lines[len(before):]
    logger.configure(handlers=[{"sink": sys.stderr, "level": "INFO"}])

    def count(text, where):
        return sum(text in line for line in where)

    check("process_rr has warn_once", setup is not None, "")
    check("the 'larger' warning shown once while the run goes on", count(LARGER, before) == 1,
          f"{count(LARGER, before)} line(s) of {len(before)}")
    check("the report gives it once more, 'repeated 4799 more times'",
          [line for line in after if LARGER in line and "repeated 4799 more times" in line] != [],
          f"{[line[-80:] for line in after]}")
    check("the 'smaller' warning once, then 'repeated 2 more times'", count(SMALLER, before) == 1
          and any(SMALLER in line and "repeated 2 more times" in line for line in after),
          f"{count(SMALLER, before)} before; after {len(after)} line(s)")
    check("a warning logged once appears once and is not reported", count(OWN, lines) == 1, f"{count(OWN, lines)}")
    check("the info line three times, the error line twice",
          count("an info line", lines) == 3 and count("an error line", lines) == 2,
          f"{count('an info line', lines)}, {count('an error line', lines)}")
    info = next((line for line in lines if "an info line" in line), "")
    check("the libraries' format", " | INFO | " in info and " | line: " in info, f"{info!r}")
    print()
    print(f"FAIL  process_rr_warn_once_unit: {len(failed)} check(s)" if failed else "PASS  process_rr_warn_once_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
