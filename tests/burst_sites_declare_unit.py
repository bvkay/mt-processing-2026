# -*- coding: utf-8 -*-
"""
Unit test for declaring Phoenix burst sites: New survey, Add sites (script and window) and Check

A scratch data root holds three synthetic Phoenix recordings
(`phoenix_files_unit.write_recording`): MTU8 and MTU5, each with `.td_150`
files and a `.td_24k` file of two bursts in every channel folder, and MTU5N,
a copy of MTU5 with its `.td_24k` files removed. scripts/new_survey.py
writes the survey; the Metadata tab of an offscreen window then runs Add
sites (its Yes/No question recorded and answered, the new_survey.py job run
for real, a basemap fetch recorded and never started).

Usage:
    python tests/burst_sites_declare_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - the first run of new_survey.py does not write MTU5H and MTU8H, each
    with exactly `bursts_of: <site>` and `sample_rate: 24000.0` (the rate of
    the burst file's header), each right after its recorded site's entry,
    or writes a burst site for MTU5N (no burst files); or `Survey.site`
    refuses MTU8H or gives it another rate than 24000;
  - on a copy of that survey without MTU8H (a comment line added in the
    sites block), `survey_check.check_survey` does not give exactly one
    `burst_site_missing` finding, at level warn, on MTU8, naming MTU8H; or
    gives one on MTU5 (declared) or MTU5N (no burst files);
  - the Metadata tab's Add sites on that survey does not ask, in one
    question, to add "1 burst site(s): MTU8H", or names a folder with no
    entry; answered Yes, its new_survey.py job does not end done, the file
    does not gain exactly MTU8H's three lines (`MTU8H:`, `bursts_of: MTU8`,
    `sample_rate: 24000.0`) with every other line and comment kept, or the
    reopened survey does not hold MTU8H, or the status line does not say
    "added 1 burst site(s): MTU8H"; then Check still gives a
    `burst_site_missing` finding, or a second Add sites asks or starts a
    job;
  - with a new folder MTU9 (a recording with bursts) put under the data
    root, the question does not name both "1 site(s) that have a folder and
    no entry: MTU9" and "1 burst site(s): MTU9H".
"""

from __future__ import annotations

import contextlib
import difflib
import importlib.util
import io
import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
# the window's new_survey.py job is a child process: it must import this tree's src too
os.environ["PYTHONPATH"] = str(REPO / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")

from mt_workbench.gui import metadata_edit  # noqa: E402
from mt_workbench.gui.app import MainWindow  # noqa: E402
from mt_workbench.gui.jobs import JobRunner  # noqa: E402
from mt_workbench.survey import Survey  # noqa: E402
from mt_workbench.survey_check import check_survey  # noqa: E402
from mt_workbench.survey_file import comment_texts  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import phoenix_files_unit  # noqa: E402  (synthetic Phoenix recordings)

SCRATCH = scratch_dir("burst_sites_declare_unit")
BOXES: list[tuple[str, str, str]] = []
ANSWERS: list[bool] = []
_real_run_now = JobRunner.run_now


def _run_now(self, label, argv, **details):
    """Record a basemap fetch instead of starting it; run any other job."""
    if any(Path(str(a)).name == "fetch_basemap.py" for a in argv):
        return -1
    return _real_run_now(self, label, argv, **details)


def _ask(parent, title, text) -> bool:
    BOXES.append(("question", title, text))
    return ANSWERS.pop(0) if ANSWERS else False


def _box(kind: str):
    def record(parent, title, text, *args, **kwargs):
        BOXES.append((kind, title, text))
        return QMessageBox.Ok
    return staticmethod(record)


JobRunner.run_now = _run_now
metadata_edit.ask_yes_no = _ask
for _kind in ("warning", "critical", "information", "question"):
    setattr(QMessageBox, _kind, _box(_kind))


def pump(app, seconds: float = 0.2) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()


def wait_for(app, done, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end and not done():
        app.processEvents()
        time.sleep(0.02)
    return done()


def write_root(root: Path) -> None:
    """Write MTU8 and MTU5 (with bursts) and MTU5N (MTU5 without its .td_24k files)."""
    shutil.rmtree(root, ignore_errors=True)
    for site, (receiver, model, mapping) in phoenix_files_unit.RECEIVERS.items():
        phoenix_files_unit.write_recording(root / site, receiver, model, mapping)
    shutil.copytree(root / "MTU5", root / "MTU5N")
    for path in (root / "MTU5N").rglob("*.td_24k"):
        path.unlink()


def new_survey(root: Path, out: Path) -> tuple[int, str]:
    """Run scripts/new_survey.py (a first run) on the root; return its exit code and output."""
    spec = importlib.util.spec_from_file_location("new_survey", REPO / "scripts" / "new_survey.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rsp = SCRATCH / "coil.rsp"
    rsp.write_text("0.1 1.0 0.0\n")
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = module.main([str(root), "--name", "BURSTS", "--instrument", "phoenix", "--out", str(out),
                            "--calibration", str(rsp)])
    return code, printed.getvalue()


def site_order(path: Path) -> list[str]:
    return [str(name) for name in (yaml.safe_load(path.read_text(encoding="utf-8"))["sites"] or {})]


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    root = SCRATCH / "raw"
    write_root(root)
    out = SCRATCH / "survey" / "survey.yaml"
    shutil.rmtree(out.parent, ignore_errors=True)
    code, printed = new_survey(root, out)
    check("the first run of new_survey.py exits 0", code in (0, None),
          f"exit {code}" + ("" if code in (0, None) else ": " + printed.strip()[-300:]))
    sites = yaml.safe_load(out.read_text(encoding="utf-8"))["sites"]
    order = site_order(out)
    for site in ("MTU5", "MTU8"):
        entry = sites.get(f"{site}H")
        check(f"{site}H is written with bursts_of {site} and the files' 24000 Hz, nothing else",
              entry == {"bursts_of": site, "sample_rate": 24000.0}, f"entry {entry}")
        check(f"{site}H comes right after {site}", f"{site}H" in order and order.index(f"{site}H") == order.index(site) + 1,
              f"order {order}")
    check("no burst site for MTU5N (no burst files)", "MTU5NH" not in sites, f"sites {order}")
    try:
        rate = Survey.from_yaml(out).site("MTU8H").sample_rate
    except ValueError as exc:
        rate = f"refused: {exc}"
    check("Survey.site takes MTU8H at 24000 Hz", rate == 24000.0, f"rate {rate}")

    # an older survey: MTU8's burst site not declared, a comment in the sites block
    text = out.read_text(encoding="utf-8")
    cut = "  MTU8H:\n    bursts_of: MTU8\n    sample_rate: 24000.0\n"
    check("the first run's text holds MTU8H's three lines", cut in text, "")
    text = text.replace(cut, "").replace("sites:\n", "sites:\n  # MTU8's bursts not declared yet\n", 1)
    older = SCRATCH / "older" / "survey.yaml"
    shutil.rmtree(older.parent, ignore_errors=True)
    older.parent.mkdir(parents=True)
    shutil.copytree(out.parent / "sensors", older.parent / "sensors")
    older.write_bytes(text.encode("utf-8"))
    findings = [f for f in check_survey(Survey.from_yaml(older)) if f.name == "burst_site_missing"]
    check("Check gives one burst_site_missing finding, warn, on MTU8, naming MTU8H",
          len(findings) == 1 and findings[0].site == "MTU8" and findings[0].level == "warn"
          and "MTU8H" in findings[0].message, f"findings {findings}")

    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.open_survey(older)
    pump(app)
    tab, runner = window.metadata_tab, window.state.runner
    jobs = len(runner.jobs)
    BOXES.clear()
    ANSWERS[:] = [False]
    started = tab.add_sites()
    question = BOXES[0][2] if len(BOXES) == 1 and BOXES[0][0] == "question" else None
    check("Add sites asks one question naming 1 burst site(s): MTU8H and no folder",
          started is False and question is not None and "1 burst site(s): MTU8H" in question
          and "that have a folder" not in question and len(runner.jobs) == jobs, f"boxes {BOXES}")
    before = older.read_bytes()
    BOXES.clear()
    ANSWERS[:] = [True]
    started = tab.add_sites()
    job = runner.jobs[-1] if len(runner.jobs) > jobs else None
    finished = wait_for(app, lambda: job is not None and job.status in ("done", "failed"), 300)
    pump(app, 0.5)
    check("answered Yes, the new_survey.py job ends done", started and finished and job.status == "done",
          f"status {job.status if job else None}: " + " | ".join(job.output[-6:] if job else []))
    after = older.read_bytes()
    old_lines = before.decode("utf-8").splitlines(keepends=True)
    new_lines = after.decode("utf-8").splitlines(keepends=True)
    ops = [(old_lines[i1:i2], new_lines[j1:j2]) for tag, i1, i2, j1, j2 in
           difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False).get_opcodes() if tag != "equal"]
    check("the file gains exactly MTU8H's three lines, every other line and comment kept",
          len(ops) == 1 and not ops[0][0] and "".join(ops[0][1]) == cut
          and comment_texts(after.decode("utf-8")) == comment_texts(before.decode("utf-8")),
          f"changes {ops}")
    status = tab.status_label.text()
    check("the status line names the burst site added", "added 1 burst site(s): MTU8H" in status, repr(status))
    check("the reopened survey holds MTU8H", "MTU8H" in window.state.configured_sites(),
          f"sites {window.state.configured_sites()}")
    findings = [f for f in check_survey(Survey.from_yaml(older)) if f.name == "burst_site_missing"]
    check("Check now gives no burst_site_missing finding", not findings, f"findings {findings}")
    jobs = len(runner.jobs)
    BOXES.clear()
    started = tab.add_sites()
    check("a second Add sites asks nothing and starts no job",
          started is False and BOXES == [] and len(runner.jobs) == jobs, f"boxes {BOXES}")

    receiver, model, mapping = phoenix_files_unit.RECEIVERS["MTU8"]
    phoenix_files_unit.write_recording(root / "MTU9", receiver, model, mapping)
    BOXES.clear()
    ANSWERS[:] = [False]
    tab.add_sites()
    question = BOXES[0][2] if BOXES else ""
    check("a new folder MTU9 with bursts: the question names MTU9 and MTU9H",
          "1 site(s) that have a folder and no entry: MTU9" in question and "1 burst site(s): MTU9H" in question,
          repr(question))
    window.close()
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  burst_sites_declare_unit: {len(failed)} check(s): {failed}" if failed else
          "PASS  burst_sites_declare_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
