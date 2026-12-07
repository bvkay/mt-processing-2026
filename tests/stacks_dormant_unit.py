# -*- coding: utf-8 -*-
"""
Unit test for the hidden Stacks tab doing no work, and the Process tab's stack commands without it (run headless)

A window started without ``--stacks`` hides its Stacks tab; hidden, the tab
must not reload, compute its availability chart or read an archive, and
the Process tab's "Build stack" and "Queue intersite" must queue the same
command lines as in a window started with the tab shown. The survey is the
scratch survey of tests/stacks_tab_unit.py (eight 100 Hz sites, stacks.yaml
with STK_H, STK_EREF, STK_EBASE, STK_EB2, STK_T, STK_EQ, STK_EQA, STK_EBW),
built by its `build_survey` in this test's own scratch folder; importing it
diverts the basemap fetch and the message boxes and records slot errors.
Counted with wrappers: `StacksTab.reload`, `AvailabilityChart._compute`,
`availability._read_batch` (the chart's archive reads),
`availability._read_masks` (its masks loads), `RunsCache.read` (any run read),
`runs_index.load` and `StacksTab._show_recipe` (reached only past the guard
of `StacksTab._update`).

Usage:
    QT_QPA_PLATFORM=offscreen python tests/stacks_dormant_unit.py

:license: MIT

**This test fails if**

1.  with stacks.yaml taken away, a window opened on the survey without the
    flag reads any archive's runs or runs_index.json (`RunsCache.read`,
    `runs_index.load`), or the chart computes, within 1.5 s of the open;
2.  with stacks.yaml back, a window without the flag, after its survey
    opens, after `reload_tabs` and after `open_survey` again, has called
    `StacksTab.reload`, computed the chart, read an archive or masks for the
    chart, or holds a live thread of the tab (the chart's read or masks
    thread, the member check's) or a chart read queued; or the tab or chart
    is not dormant (`active` False);
3.  closing that window raises in a slot or takes 30 s or more;
4.  with the Stacks tab never shown, the Process tab (station L, remote R,
    window 00:00-01:10) does not give, for every recipe of stacks.yaml once
    its reads have landed, the same Queue intersite state (enabled, command
    line, the hint's first line), and the same queued command lines for
    Build stack (STK_T) and Queue intersite (every enabled base recipe), as
    a window started with ``show_stacks=True`` once its chart's reads and
    the picker's have landed; or, in the window without the flag, the
    picker read no archive (the recipes' judgement needs runs) or the chart
    computed or read during it; or STK_EQ is not refused there on Q's end
    (the case the cache alone, never read, gets wrong);
5.  `edit_recipe("STK_EBASE")` on a window without the flag does not make
    the tab visible, current and active, reload it exactly once, put
    STK_EBASE in its recipe combo, and have the chart compute and read every
    archive (one row per survey.yaml site, every 100 Hz row read);
6.  a window with ``show_stacks=True`` does not reload the tab at open and
    compute its chart;
7.  on a window without the flag (runs_index.json taken away), with
    `state.archive_changed` emitted for a site, `masks_reader.ready`
    emitted, `chart.refresh()` called and the recipe form's `changed`
    emitted (what an edit of the form sends the tab), the chart computes,
    reads an archive or masks, or the tab works out a recipe
    (`_show_recipe`); or a pass forced on the dormant chart (its `_compute`
    called directly) queues or starts an archive read. Each of the three
    dormant guards removed (`AvailabilityChart._recompute`,
    `AvailabilityChart._queue_reads`, `StacksTab._update`) trips this.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
os.environ.pop("MT_WORKBENCH_STACKS", None)

from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

import stacks_tab_unit as stu  # noqa: E402  (its import diverts run_now and the message boxes)
from _scratch import scratch_dir  # noqa: E402

from mt_workbench import stacks  # noqa: E402
from mt_workbench.gui import availability, runs_index  # noqa: E402
from mt_workbench.gui.app import MainWindow  # noqa: E402
from mt_workbench.gui.availability_model import RunsCache  # noqa: E402
from mt_workbench.gui.tabs.stacks import StacksTab  # noqa: E402
from mt_workbench.survey import Survey  # noqa: E402

START, END = "2024-03-01 00:00", "2024-03-01 01:10"
COUNTS = {"reload": 0, "compute": 0, "chart_reads": 0, "masks": 0, "runs_read": 0, "index_load": 0,
          "show_recipe": 0}
failures: list[str] = []


def check(ok: bool, msg: str) -> None:
    """Print a PASS/FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        failures.append(msg)


def counting(owner, name: str, key: str) -> None:
    """Replace `owner.name` by a wrapper that adds one to COUNTS[key] per call."""
    real = getattr(owner, name)

    def wrapper(*args, **kwargs):
        COUNTS[key] += 1
        return real(*args, **kwargs)

    setattr(owner, name, wrapper)


counting(StacksTab, "reload", "reload")
counting(availability.AvailabilityChart, "_compute", "compute")
counting(availability, "_read_batch", "chart_reads")
counting(availability, "_read_masks", "masks")
counting(RunsCache, "read", "runs_read")
counting(runs_index, "load", "index_load")
counting(StacksTab, "_show_recipe", "show_recipe")


def zero() -> None:
    """Set every counter to 0."""
    for key in COUNTS:
        COUNTS[key] = 0


def pump(app, seconds: float) -> None:
    """Let queued signals, timers and threads' results run for `seconds`."""
    end = time.time() + seconds
    while True:
        app.processEvents()
        if time.time() >= end:
            return
        time.sleep(0.005)


def wait_until(app, predicate, timeout: float, what: str) -> bool:
    """Pump until `predicate()` holds; record a failure after `timeout` seconds."""
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    check(False, f"timed out after {timeout:g} s waiting for {what}")
    return False


def threads_alive(window) -> list[str]:
    """Return the Stacks tab's threads that are alive, by name."""
    tab = window.stacks_tab
    out = []
    for name, thread in (("chart read", tab.chart._thread), ("chart masks", tab.chart._masks_thread),
                         ("member check", tab.check._thread)):
        if thread is not None and thread.isRunning():
            out.append(name)
    return out


def dormant_state(window, when: str) -> None:
    """Criterion 2 at one moment: nothing of the tab has run."""
    tab = window.stacks_tab
    quiet = {k: COUNTS[k] for k in ("reload", "compute", "chart_reads", "masks")}
    active = (getattr(tab, "active", True), getattr(tab.chart, "active", True))  # code with no dormant tab: True
    check(not any(quiet.values()) and not threads_alive(window) and tab.chart.reads_pending() == 0
          and not any(active),
          f"(2) {when}: the hidden tab did nothing: {quiet}, threads {threads_alive(window)}, "
          f"queued {tab.chart.reads_pending()}, active {active}")


def close(app, window, label: str) -> None:
    """Criterion 3: close the window; it returns in under 30 s with no slot raising."""
    errors = len(stu.SLOT_ERRORS)
    started = time.time()
    window.close()
    took = time.time() - started
    pump(app, 0.2)
    window.deleteLater()
    pump(app, 0.1)
    check(took < 30.0 and len(stu.SLOT_ERRORS) == errors,
          f"(3) {label}: close() returned in {took:.1f} s, slot errors {stu.SLOT_ERRORS[errors:]}")


def drop_index(yaml_path: Path) -> None:
    """Remove the workspace's runs_index.json, so a window reads the archives itself."""
    (yaml_path.parent / "work" / "mth5" / runs_index.INDEX_FILE).unlink(missing_ok=True)


def process_commands(app, window, survey) -> tuple[dict, list]:
    """Return {recipe: (enabled, argv, hint)} and the command lines queued, for station L, remote R and START-END.

    Each recipe is chosen in the picker, the picker's reads (and a shown
    chart's) are waited for, then its Queue intersite state is taken and the
    button clicked when enabled; STK_T's Build stack is clicked too.
    """
    process, builder = window.process_tab, window.process_tab.stack_builder
    chart = window.stacks_tab.chart
    recorded: list[list[str]] = []
    real_add = window.state.runner.add

    def record(label, argv, **details):
        recorded.append([str(a) for a in argv])
        return real_add(label, argv, **details)

    window.state.runner.add, window.state.runner.run_queue = record, (lambda: None)
    process.select_station("L")
    pump(app, 0.2)
    process.remote_combo.setCurrentIndex(process.remote_combo.findData("R"))
    process.window_bar.set_window(START, END)
    pump(app, 0.2)
    states = {}
    pending = getattr(builder, "reads_pending", lambda: 0)  # a picker that reads nothing itself: 0
    for name in stacks.load_recipes(survey)[0]:
        builder.select_recipe(name)
        wait_until(app, lambda: pending() == 0 and chart.reads_pending() == 0, 60,
                   f"the reads for {name}")
        pump(app, 0.3)
        wait_until(app, lambda: pending() == 0 and chart.reads_pending() == 0, 60,
                   f"the reads for {name}, again")
        argv = builder.intersite_argv()
        states[name] = (builder.intersite_button.isEnabled(), argv, builder.hint.text().splitlines()[0])
        if builder.intersite_button.isEnabled():
            builder.intersite_button.click()
        if name == "STK_T":
            process.build_button.click()
        pump(app, 0.1)
    return states, recorded


def main() -> None:
    print(__doc__.split("**This test fails if**")[1].rstrip())
    print()
    begun = time.time()
    stu.SCRATCH = scratch_dir("stacks_dormant_unit")  # build_survey empties its folder: never the unit test's
    yaml_path = stu.build_survey()
    survey = Survey.from_yaml(yaml_path)
    stacks_path = yaml_path.parent / "stacks.yaml"
    app = QApplication.instance() or QApplication(sys.argv)

    # ---------------------------------------------------------------- (1)
    stacks_text = stacks_path.read_bytes()
    stacks_path.unlink()
    drop_index(yaml_path)
    zero()
    window = MainWindow(survey_yaml=yaml_path)
    window.show()
    pump(app, 1.5)
    check(COUNTS["runs_read"] == 0 and COUNTS["index_load"] == 0 and COUNTS["compute"] == 0,
          f"(1) no stacks.yaml: no run read, no runs_index.json read, no chart pass at open: {COUNTS}")
    close(app, window, "no stacks.yaml")
    stacks_path.write_bytes(stacks_text)

    # ---------------------------------------------------------------- (2), (3)
    zero()
    window = MainWindow(survey_yaml=yaml_path)
    window.show()
    pump(app, 1.0)
    dormant_state(window, "after the survey opened")
    window.reload_tabs()
    pump(app, 1.0)
    dormant_state(window, "after reload_tabs")
    window.open_survey(yaml_path)
    pump(app, 1.0)
    dormant_state(window, "after open_survey again")
    check(not window.tabs.isTabVisible(window.tabs.indexOf(window.stacks_tab)), "(2) the Stacks tab is hidden")
    close(app, window, "the hidden tab never shown")

    # ---------------------------------------------------------------- (7)
    drop_index(yaml_path)
    window = MainWindow(survey_yaml=yaml_path)
    window.show()
    pump(app, 1.0)
    zero()
    chart = window.stacks_tab.chart
    window.state.archive_changed.emit("L")
    window.state.masks_reader.ready.emit()
    chart.refresh()
    window.stacks_tab.form.changed.emit()
    pump(app, 1.0)
    quiet = {k: COUNTS[k] for k in ("compute", "chart_reads", "masks", "runs_read", "show_recipe")}
    check(not any(quiet.values()) and chart.reads_pending() == 0 and not threads_alive(window),
          f"(7) archive_changed, masks ready, refresh and a form change on the hidden tab: nothing worked out or "
          f"read: {quiet}, queued {chart.reads_pending()}, threads {threads_alive(window)}")
    zero()
    chart._compute()  # a pass forced on the dormant chart: it must queue no read
    pump(app, 1.0)
    check(chart.reads_pending() == 0 and COUNTS["chart_reads"] == 0 and COUNTS["runs_read"] == 0,
          f"(7) a pass forced on the dormant chart queues and starts no read: queued {chart.reads_pending()}, "
          f"batches {COUNTS['chart_reads']}, runs read {COUNTS['runs_read']}")
    close(app, window, "the forced pass")

    # ---------------------------------------------------------------- (4)
    drop_index(yaml_path)
    zero()
    window = MainWindow(survey_yaml=yaml_path)
    window.show()
    pump(app, 0.5)
    hidden_states, hidden_queued = process_commands(app, window, survey)
    picker_reads = COUNTS["runs_read"]
    chart_work = {k: COUNTS[k] for k in ("reload", "compute", "chart_reads", "masks")}
    close(app, window, "the hidden tab, the Process commands")
    drop_index(yaml_path)
    zero()
    window = MainWindow(survey_yaml=yaml_path, show_stacks=True)
    window.show()
    pump(app, 0.5)
    chart = window.stacks_tab.chart
    wait_until(app, lambda: chart.reads_pending() == 0 and chart.rows()
               and all(r.runs is not None for r in chart.rows() if r.site != "S1"), 60, "the shown chart's reads")
    # ---------------------------------------------------------------- (6)
    check(COUNTS["reload"] >= 1 and COUNTS["compute"] >= 1,
          f"(6) show_stacks=True: the tab reloaded and its chart computed at open: {COUNTS}")
    shown_states, shown_queued = process_commands(app, window, survey)
    close(app, window, "the shown tab, the Process commands")
    differ = {name: (hidden_states.get(name), shown_states.get(name))
              for name in set(hidden_states) | set(shown_states) if hidden_states.get(name) != shown_states.get(name)}
    check(not differ and len(hidden_states) == 8,
          f"(4) Queue intersite judged alike for {len(hidden_states)} recipes with the tab hidden and shown; "
          f"differ: {differ}")
    check(hidden_queued == shown_queued and len(hidden_queued) >= 2,
          f"(4) the same {len(hidden_queued)} command lines queued (Build stack and Queue intersite): "
          f"{[q[3:] for q in hidden_queued]}; shown {[q[3:] for q in shown_queued]}")
    for name, (enabled, _argv, hint) in sorted(hidden_states.items()):
        print(f"     {name}: enabled {enabled}; {hint}")
    eq = hidden_states.get("STK_EQ", (True, None, ""))
    check(not eq[0] and "membership changes inside the window" in eq[2] and "Q ends" in eq[2],
          f"(4) the hidden-tab window refuses STK_EQ on Q's end: {eq[2]!r}")
    check(picker_reads > 0 and not any(chart_work.values()),
          f"(4) the hidden-tab window: the picker read {picker_reads} archive(s), the Stacks tab did nothing: "
          f"{chart_work}")

    # ---------------------------------------------------------------- (5)
    drop_index(yaml_path)  # the chart reads every archive itself
    zero()
    window = MainWindow(survey_yaml=yaml_path)
    window.show()
    pump(app, 0.5)
    tab = window.stacks_tab
    window.edit_recipe("STK_EBASE")
    pump(app, 0.3)
    wait_until(app, lambda: tab.chart.reads_pending() == 0 and tab.chart.rows()
               and all(r.runs is not None for r in tab.chart.rows() if r.site != "S1"), 60, "the chart's reads")
    rows = tab.chart.rows()
    index = window.tabs.indexOf(tab)
    check(window.tabs.isTabVisible(index) and window.tabs.currentWidget() is tab
          and getattr(tab, "active", True) and getattr(tab.chart, "active", True)
          and COUNTS["reload"] == 1 and tab.recipe_combo.currentData() == "STK_EBASE",
          f"(5) edit_recipe: visible {window.tabs.isTabVisible(index)}, current {window.tabs.currentWidget() is tab}, "
          f"active {getattr(tab, 'active', None)}/{getattr(tab.chart, 'active', None)}, reloads {COUNTS['reload']}, "
          f"recipe {tab.recipe_combo.currentData()}")
    check(COUNTS["compute"] >= 1 and COUNTS["chart_reads"] >= 1 and len(rows) == len(survey.site_names())
          and all(r.runs is not None for r in rows if r.site != "S1"),
          f"(5) edit_recipe: the chart computed ({COUNTS['compute']}) and read ({COUNTS['chart_reads']} batch(es)): "
          f"{len(rows)} rows, unread {[r.site for r in rows if r.runs is None]}")
    close(app, window, "after edit_recipe")

    if failures:
        print(f"\nFAIL  stacks_dormant_unit ({len(failures)} failure(s))")
        sys.exit(1)
    print(f"\nPASS  stacks_dormant_unit ({time.time() - begun:.0f} s)")


if __name__ == "__main__":
    main()
