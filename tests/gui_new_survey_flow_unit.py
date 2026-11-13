# -*- coding: utf-8 -*-
"""
Unit test for the Metadata tab: New survey, Save, Add sites, Check, the swap boxes, Rebuild archive (headless)

The tab is driven offscreen on a synthetic survey: three site folders S01,
S02 and S03 under a scratch data root, each holding one small synthetic
B423 file (`new_survey_unit.write_b423`) named by its epoch, and a
survey.yaml written by hand with LF line endings, a `defaults:` block,
entries for S01 and S02 only, a comment line inside the `sites:` block and
an inline comment on one of S02's keys. A second survey of 40 sites is wide
and long enough to scroll both ways, and a folder of synthetic Phoenix
recordings (`phoenix_files_unit.write_recording`) is the data of one New
survey job. Message boxes are replaced by recorders, a basemap fetch is
recorded instead of started, and an ingest_site.py job is recorded and
never run, so the test runs offline; the end of a recorded job is played
by emitting the runner's `job_finished`. The Add sites job and the Phoenix
New survey job run scripts/new_survey.py for real, and one part
(`test_apply_real`) runs scripts/ingest_site.py for real on a synthetic
LEMI-423 file whose ex and ey differ, with a job that exits 3 played by a
command that does.

This test fails if:

- a Save of one edited cell (S02's dipole_length_ex, 48 to 45) changes a
  line of survey.yaml other than that key's line, drops or changes a
  comment, changes a line ending, leaves no survey.yaml.previous holding
  the bytes before the Save, does not give the new value through
  `Survey.site`, or the status line is not "Saved 1 change at 1 site."
  with the earlier copy named in its tooltip;
- "47 m" typed in that cell is saved, or the status line does not say to
  type the number alone;
- the same cell typed equal to the `defaults:` value (50) does not remove
  S02's own key on Save, with that one line the only change; or the status
  line's tooltip, after it and after an emptied cell, does not say that the
  key was removed and that S02 takes 50.0 from `defaults:`;
- a cell of the S03 row (a folder with no entry) can be edited, is not
  greyed, or lacks the "no entry yet" tooltip; or the S01 and S02 rows lose
  their editable cells;
- Import site table replaces the latitude S01 shows with the table's
  different one or does not name that disagreement; does not fill the
  elevation S01 lacks; does not set S01's dipole_length_ey; changes a cell
  of the S03 row or does not name S03 as a site with no entry; does not
  count one matched site as in the file and one changed; or the Save after
  it does not write those two values into S01's entry alone, S03 still
  without an entry and the comments as they were;
- the New survey form, given a survey name of 31 characters, is accepted,
  or does not show the message of `mt_workbench.survey.check_survey_name`
  in one warning box; or a name of 30 characters is not accepted;
- New survey... on a survey.yaml that exists starts a job, changes the file,
  or does not say in one box that the file exists and to open it and press
  Add sites; or the command line built for a new survey holds `--force`;
- a survey.yaml that holds `generated_by: scripts/new_survey.py` (a file
  that script only adds to) shows the yellow line or asks before Save; or
  one that names another script, or a longer text that only mentions
  new_survey.py, shows no yellow line or is saved without the question;
- the New survey form does not open on "auto (from the files)" with the
  channels box empty and off, or its command line then holds `--instrument`
  or `--channels`; with the usual dipole length 45 and azimuths 0 and 90 it
  does not hold `--dipole-length 45.0`, or with 50, 0 and 90 it holds
  `--dipole-length` or `--azimuths`; azimuths 10 and 100 do not give
  `--azimuths 10.0 100.0`; with phoenix chosen the dipole box is on, or a
  length typed before is passed; the electric gain and the clock zone add
  their flags when empty, or not when filled; a gain that is not a number
  closes the form; or the command line of the form, run on a folder of
  Phoenix recordings under auto, exits other than 0;
- Add sites with an unsaved edit starts a job or asks, or does not say to
  save first; with S03 the only folder with no entry, it does not ask with
  S03 in the question, starts a job when the answer is No, or, answered
  Yes, starts a job whose command line holds `--force` or differs from the
  re-run (the data folder, `--name` and `--out` of the open survey); after
  the job the table does not hold S03 as a row with editable cells, a line
  of S01's or S02's entry or a comment changes, or the status line does
  not show the script's "added 1 site(s): S03" line; a second Add sites
  starts a job or does not say there is nothing to add; a folder S05 put
  under the data folder while the survey is open is not named by the next
  Add sites; with data_root on a drive that is not connected, Add sites
  starts a job, asks, changes the file, or does not say that the data
  folder was not found and to connect the drive or correct data_root;
- Check does not list a folder named S.4 (site_name, STOP) before the
  folders S.4 and S03 with no entry (folder_without_entry) and S02's missing
  position (no_position, WARN), one row each, with the level, site, name and
  message that scripts/check_survey.py --all prints for them, or misses a
  folder S06 put there after the survey was opened; or its caption lacks
  the command's line on the usual dipoles and its count line; or a double
  click on a finding does not set `State.site` to its site and select its row;
  or opening another survey leaves a finding or the caption of the list;
- Save of a survey.yaml that is read-only, or that another program holds
  open, holds the window for more than five seconds, writes the file, or
  does not say in its box that the file is open in another program or
  read-only;
- the swap columns are not headed "Ex and Ey swapped" and "Hx and Hy
  swapped", or their tooltips do not say in two sentences that ingest
  exchanges the samples (for the electric lines, that the lengths and
  azimuths are declared for the lines after the exchange) and that a tick
  and Save survey.yaml build the site's data again, or still send the
  student to Rebuild archive; the S03 boxes can be ticked or are not greyed;
- a ticked box is saved as anything but the one line `swap_e: true` (or
  `swap_h: true`) at the end of that site's entry, or a Save of a tick
  changes any other line of the file, a line of another entry or a comment;
  unticking leaves the key in the file; a Save of a swap at a site with no
  archive (S01) starts a job; a Save that ticks a box at S01 and one at S02
  (archived) starts other than exactly one job, `ingest_site.py
  <survey.yaml> S02 --force`, asks a question, or its status line is not
  "Saved. S02: applying the swap to its data ...";
- the electric gain cell of a derived EDL row (S02L) can be edited, is not
  greyed or does not name S02's row in its tooltip;
- on an EDL row with an archive (S02), the electric gain tooltip does not
  say that an edit and Save survey.yaml build the site's data again, or a
  Save that changed the gain starts other than one rebuild of S02, or its
  status line does not say it applies the electric gain;
- two archived sites in one Save (S01 and S02): the second job starts
  before the first ends, or does not start when the first fails; a job of
  the Process tab's queue running when the first ends makes the second
  start before it ends, or changes whether the runner drains its queue; or
  the last status line does not say that S02 was applied and name the
  failed S01 in red with Rebuild archive as the way to try again; after a
  Save of S01 and S02 that both end well, the last line does not name
  S01's derived site S01L and its time stack STK_A, or its tooltip lacks
  their commands; a failed rebuild that left no archive does not send the
  student to Build MTH5 on the Time Series tab; a Save while a read of an
  archive holds `State.archive_lock` starts its rebuild before the read
  ends, and a Save made while that rebuild waits (no job running) is not
  refused; a burst row S01H (bursts_of S01) whose archive records no
  exchange is not marked once S01 is ticked and saved, or S01H and its
  ingest_site.py --force command are not named after S01's rebuild; an
  archive file that does not open leaves its archive cell unmarked, or the
  mark stays once the file opens, or a file held open by a window read
  at the time is marked; a site whose rebuild waits behind
  another's carries the mark that sends the student to Rebuild archive;
  Cancel or Reset queue
  during S01's rebuild (two sites saved) is followed by a rebuild of S02,
  or the line does not say that both are stopped and not in their data;
  another survey opened during S01's rebuild has S02 built after it;
- a Save with a swap pending at an archived site while a job runs, or with
  the site's raw data folder not found, writes the file, starts a job, or
  drops the edit from the table, or its red line does not say what to do;
  the same Save without the swap, while the job runs, is refused; a refusal
  while the basemap fetch runs does not name that job;
- on a real archive of a synthetic LEMI-423 file (`test_apply_real`): a
  `swap_e: true` typed into the file by hand over the unswapped archive is
  not marked on the tick box, with the tooltip saying it is ticked in
  survey.yaml and not in the data; unticking it and saving starts a job;
  with S01 shown in the Time Series tab, then ticked and saved, the
  window reads S01 as having an archive while the job runs, or the Time
  Series tab's load of its window, or the tree row of S01, does not say
  that it is being built; the
  job does not end with exit 0, the archive's ex samples are not its former
  ey samples (and the reverse), its run comment does not record the swap,
  the box is still marked, the status line is not "S01: swap applied.
  Process the site again for new results.", or the data the Time Series
  tab holds for S01 are not the exchanged ones; a rebuild that exits 3
  does not give a red line saying the change is saved but not in the data,
  leaves the box other than as saved, or leaves it unmarked with the
  tooltip of an exchange in the data that survey.yaml does not tick;
  scripts/ingest_site.py --force on a raw file that cannot be read exits 0
  or does not keep the archive it was to replace;
  `recorded_swaps` does not read the swap_e piece of a Phoenix run, the
  swap_h piece of a burst run, or reads a swap in a comment that only
  mentions one (a piece that holds "swap_h:" after its start);
- with no survey reopened in between, the window keeps the segment it
  holds of S01 after a Rebuild archive job of S01 that ended well, or
  after one that failed, or holds it once such a job starts; or a new
  archive of S01 leaves the Cross-powers tab's windows and store of S01;
- a job of the Run queue that the runner starts when a Save's first
  rebuild ends does not run before the Save's second rebuild;
- with S02L, S02D and S02SL derived from S02 and holding archives (and
  S02X derived from it with none), the question of Rebuild archive does not
  name S02L with scripts/decimate_site.py at its rate, S02D with
  scripts/diagonal_site.py and S02SL alone, or names S02X; after the
  rebuild a Save of S02's swap started, the status line does not name S02L,
  S02D, S02SL and the time stack STK_A with S02 as a member, names S02X or
  the band stack STK_B, or its tooltip lacks the commands;
- the swap boxes of a derived row (S01L, derived_from S01), a burst row
  (S01H, bursts_of S01) or an observatory row (OBS, instrument
  intermagnet) can be ticked or are not greyed, do not show the value the
  site reads (S01H shows the swap_h of S01), or lack a tooltip naming S01
  (or, for OBS, saying it is an observatory); or the boxes of S01 cannot be
  ticked;
- Rebuild archive is enabled with no site selected, for a site with no
  archive, for a folder with no entry (that has an archive), for an entry
  with an archive and no raw data folder, or while a job runs; it is not
  enabled for S02 (entry, raw data folder, archive); with a ticked box not
  yet saved it starts a job or asks, or does not say to press Save
  survey.yaml first; it starts a job when the answer is No; its question is not "Rebuild the archive of S02 from its
  raw data? The present archive is replaced." with the sentence on the
  filtered variant for a site with declared filters; or the command it
  queues is anything but `<python> scripts/ingest_site.py <survey.yaml> S02
  --force`; or the status line does not report the finished job; or,
  after the job, the archive and dc level cells of S02 do not read the
  archive as it is, or an unsaved edit of S01 is dropped;
- after the 40-site table is scrolled fully to the right, at the middle of
  its rows, after one row is made taller, and after a sort by latitude, the
  fixed site column is not at the left edge of the rows, on top, or shows
  at the height of a row a site other than that row's; a click on its
  header does not sort the table by site; the fixed column and the table
  disagree on the selected row, or a click in the fixed column does not
  select that row and set `State.site`; or, after the sort and the
  scrolling, the table holds an unsaved change, or an edit of one row is
  saved into another site's entry; with the table scrolled anywhere, a
  cell made current by a click, by the program or by the Left key lies
  partly under the fixed column; or a drag of the site column's header
  edge does not widen it, or leaves the fixed column and the table at
  different widths;
- with real archives of S01 and S02 (`write_archive`; S02 records an
  exchange of ex and ey that survey.yaml does not tick), counting each
  opening of their files: opening the survey opens either archive other
  than once; a second fill of the table, the reopening of a Save of S02's
  swap equal to its data, or a refresh of S01's row opens one while no
  file changed, or that Save starts a rebuild or leaves the mark; the dc
  level cell (text, sort key, colour, tooltip) or a swap mark of S01 or
  S02 differs from what `recorded_levels` and `recorded_swaps` read from
  the same file; after a rebuild of S01 that wrote a new file its row
  does not show the new dc level and swap_h mark, or the file was opened
  other than once; an archive file that does not open is not marked, or
  is not opened exactly once at each of two fills, or its dc level cell
  does not read "-" with "archive unreadable: " in its tooltip; a Save
  that unticks a swap of that site does not build it again; a file read
  while a window read holds it open is marked, or is not opened exactly
  once when the lock is released;
- drawn on screen, S02's marked Ex and Ey box is not in the notice colour
  at a point right of its tick box with its row not selected, selected,
  or selected with the focus elsewhere, or is in it inside its tick box
  (the box not drawn); the unmarked Hx and Hy box of the selected row is
  not in the selection colour; the text of the unmarked archive cell of
  the selected row is not in the selection text colour; a click on the
  marked box does not tick it; or the marked archive cell of S01, whose
  file does not open, is not in the notice colour with text in the text
  colour, selected or not.

Mutations that must make it fail: Save put back on a rewrite of the whole
`sites:` block with `yaml.safe_dump`, as before the writer (the comments
are lost and no survey.yaml.previous is made); the status line given only
the summary lines that end in "check it" (a removal is not shown); the form
accepted without the check of the name; New survey... starting its job on a
survey.yaml that exists; the yellow line and the question for every
`generated_by`; neither of them for any text that contains new_survey.py;
the instrument passed under auto; `--dipole-length` passed when unchanged;
Add sites run with unsaved edits; Add sites given `--force`; Add sites
and Check on the folders listed when the survey was opened; the Check
double click not setting the site; the Check list left in place when
another survey is opened; Save with the writer's twenty tries;
every tick written as swap_e; an untick written as false; a tick written
into the first row's site; no rebuild started after a swap change; the
second rebuild started at once after the first; a rebuild started by
run_now while another job runs; a Save with a swap pending allowed while
a job runs; the mark left out; the window keeping its loaded segment after
the job; Rebuild archive enabled without an archive, for a folder with no
entry, or while a job runs; `--force` left out of the rebuild command; the fixed column
hidden; its vertical scrolling not in step; its row heights not in step;
its own copy of the site column in place of the table's model; its own
selection.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/gui_new_survey_flow_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import difflib
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import yaml

if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from mt_workbench.gui import metadata_edit  # noqa: E402
from mt_workbench.gui.app import MainWindow  # noqa: E402
from mt_workbench.gui.jobs import JobRunner  # noqa: E402
from mt_workbench.gui.tabs.metadata import COLUMNS, NO_ENTRY_TIP  # noqa: E402
from mt_workbench.gui.site_tree import WINDOW_ROLE  # noqa: E402
from mt_workbench.gui.theme import BAD_COLOUR, DISABLED, NOTICE_COLOUR  # noqa: E402
from mt_workbench.survey import Survey, check_survey_name  # noqa: E402
from mt_workbench.survey_file import comment_texts  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
from new_survey_unit import write_b423  # noqa: E402  (a synthetic LEMI-423 file with a header)
import phoenix_files_unit  # noqa: E402  (synthetic Phoenix recordings)

SCRATCH = scratch_dir("gui_new_survey_flow_unit")
EPOCH = 1624510579
BOXES: list[tuple[str, str, str]] = []  # modal boxes: (kind, title, text)
FETCHES: list[list[str]] = []
INGESTS: list[list[str]] = []  # ingest_site.py command lines, recorded and never run
RUN_INGESTS = [False]  # True while a part runs ingest_site.py jobs for real
ANSWERS: list[bool] = []  # the answers metadata_edit.ask_yes_no gives, in turn; empty: No
NOTCH = [{"notch": {"f0": 50, "harmonics": 1, "q": 30, "passes": 2}}]
_real_run_now = JobRunner.run_now

SURVEY_TEXT = """\
name: flow
instrument: lemi423
sample_rate: 1000
data_root: {raw}
workspace: {work}
defaults:
  dipole_length_ex: 50.0
  dipole_length_ey: 50.0
  azimuth_ex: 0.0
  azimuth_ey: 90.0
sites:
  # dipoles of S01 and S02 taped on the day
  S01:
    latitude: -31.5
    longitude: 138.5
  S02:
    latitude: -31.6  # from the handheld GPS
    longitude: 138.6
    elevation: 240.0
    dipole_length_ex: 48.0
"""
IMPORT_CSV = ("site,latitude,elevation,dipole_length_ex,dipole_length_ey\n"
              "S01,-31.7,251,,47\n"
              "S02,-31.6,,50,\n"
              "S03,,,40,\n"
              "S99,,,40,\n")


def _recording_run_now(self, label, argv, **details):
    """Record a fetch_basemap.py or ingest_site.py job instead of starting it; run any other job as usual."""
    argv = [str(a) for a in argv]
    if any(Path(a).name == "fetch_basemap.py" for a in argv):
        FETCHES.append(argv)
        return -1
    if any(Path(a).name == "ingest_site.py" for a in argv) and not RUN_INGESTS[0]:
        INGESTS.append(argv)
        return -1
    return _real_run_now(self, label, argv, **details)


def _ask(parent, title, text) -> bool:
    """Record a Yes/No question and give the next answer of ANSWERS (No when none is left)."""
    BOXES.append(("question", title, text))
    return ANSWERS.pop(0) if ANSWERS else False


def _box(kind: str):
    def record(parent, title, text, *args, **kwargs):
        BOXES.append((kind, title, text))
        return QMessageBox.Ok
    return staticmethod(record)


JobRunner.run_now = _recording_run_now
metadata_edit.ask_yes_no = _ask
for _kind in ("warning", "critical", "information", "question"):
    setattr(QMessageBox, _kind, _box(_kind))


def pump(app: QApplication, seconds: float = 0.2) -> None:
    """Let queued signals and layout work run."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()


def make_survey() -> Path:
    """Write the survey of the module docstring into the scratch folder; return its survey.yaml."""
    root = SCRATCH / "flow"
    shutil.rmtree(root, ignore_errors=True)
    for k, site in enumerate(("S01", "S02", "S03")):
        write_b423(root / "raw" / site / f"{EPOCH}.B423", 36 + k, "2.1", -31.5 - k / 10, 138.5 + k / 10, 200.0,
                   EPOCH)
    (root / "work").mkdir()
    path = root / "survey.yaml"
    path.write_bytes(SURVEY_TEXT.format(raw=(root / "raw").as_posix(), work=(root / "work").as_posix())
                     .encode("utf-8"))
    return path


def make_wide() -> Path:
    """Write a survey of 40 sites W00 to W39, each with a folder and an entry; return its survey.yaml."""
    root = SCRATCH / "wide"
    shutil.rmtree(root, ignore_errors=True)
    lines = ["name: wide", "instrument: lemi423", "sample_rate: 1000", f"data_root: {(root / 'raw').as_posix()}",
             f"workspace: {(root / 'work').as_posix()}", "defaults:", "  dipole_length_ex: 50.0", "sites:"]
    for k in range(40):
        site = f"W{k:02d}"
        (root / "raw" / site).mkdir(parents=True)
        (root / "raw" / site / f"{EPOCH}.B423").write_bytes(b"")
        lines += [f"  {site}:", f"    latitude: {-30.0 - (k * 7 % 40) / 10:.1f}", "    longitude: 138.0",
                  "    notes: a note long enough to make the table wider than the window"]
    (root / "work").mkdir()
    path = root / "survey.yaml"
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return path


def wait_for(app: QApplication, done, seconds: float) -> bool:
    """Pump events until `done()` is true or the time is up; return `done()`."""
    end = time.time() + seconds
    while time.time() < end and not done():
        app.processEvents()
        time.sleep(0.02)
    return done()


def changes(before: bytes, after: bytes) -> list[tuple[list[str], list[str]]]:
    """Return each changed run of lines as (old lines, new lines), line endings included."""
    old = before.decode("utf-8").splitlines(keepends=True)
    new = after.decode("utf-8").splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return [(old[i1:i2], new[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]


def find(table, site: str, column: str):
    """Return the cell of `site`'s row in `column` of the Metadata table."""
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == site)
    return table.item(row, COLUMNS.index(column))


def test_form(app, window, check) -> None:
    """The New survey form: auto, the usual dipoles, the two optional fields, a Phoenix folder under auto."""
    state = window.state
    dialog = metadata_edit.NewSurveyDialog(SCRATCH / "forms", window)
    dialog.folder_edit.setText(str(SCRATCH / "flow" / "raw"))
    out = SCRATCH / "forms" / "x" / "survey.yaml"

    def argv() -> list[str]:
        return metadata_edit.new_survey_argv(state, dialog.values(), out)

    def flag(args: list[str], name: str, n: int = 1):
        return args[args.index(name) + 1:args.index(name) + 1 + n] if name in args else None

    first = dialog.instrument_combo.currentText()
    args = argv()
    check("the form opens on auto, the channels box empty and off, and passes neither --instrument nor --channels",
          first == metadata_edit.AUTO and dialog.channels_combo.count() == 0
          and not dialog.channels_combo.isEnabled() and "--instrument" not in args and "--channels" not in args,
          f"instrument {first!r}, channels {dialog.channels_combo.count()} item(s), argv {args[3:]}")
    check("with 50, 0 and 90 the command line holds no --dipole-length or --azimuths",
          "--dipole-length" not in args and "--azimuths" not in args, str(args[3:]))
    dialog.dipole_spin.setValue(45.0)
    args = argv()
    check("a usual dipole length of 45 gives --dipole-length 45.0 and no --azimuths",
          flag(args, "--dipole-length") == ["45.0"] and "--azimuths" not in args, str(args[3:]))
    dialog.azimuth_ex_spin.setValue(10.0)
    dialog.azimuth_ey_spin.setValue(100.0)
    args = argv()
    check("azimuths 10 and 100 give --azimuths 10.0 100.0", flag(args, "--azimuths", 2) == ["10.0", "100.0"],
          str(args[3:]))
    check("the empty gain and clock zone give no flag", "--electric-gain" not in args
          and "--clock-timezone" not in args, str(args[3:]))
    dialog.gain_edit.setText("10")
    dialog.clock_edit.setText("Australia/Perth")
    args = argv()
    check("a filled gain and clock zone give --electric-gain 10 and --clock-timezone Australia/Perth",
          flag(args, "--electric-gain") == ["10"] and flag(args, "--clock-timezone") == ["Australia/Perth"],
          str(args[3:]))
    dialog.instrument_combo.setCurrentText("phoenix")
    args = argv()
    check("with phoenix the dipole box is off, says why, and the length typed before is not passed",
          not dialog.dipole_spin.isEnabled() and "record their dipole lengths" in dialog.dipole_spin.toolTip()
          and "--dipole-length" not in args and flag(args, "--instrument") == ["phoenix"], str(args[3:]))
    dialog.instrument_combo.setCurrentText("lemi423")
    args = argv()
    check("with lemi423 the instrument and its default channels are passed, and the dipole box is on",
          flag(args, "--instrument") == ["lemi423"] and flag(args, "--channels") is not None
          and dialog.dipole_spin.isEnabled(), str(args[3:]))
    BOXES.clear()
    dialog.gain_edit.setText("ten")
    dialog.name_edit.setText("forms_gain")
    dialog._accept()
    check("a gain that is not a number keeps the form open with one warning box",
          dialog.result() != QDialog.Accepted and len(BOXES) == 1 and BOXES[0][0] == "warning"
          and "Electric gain (EDL)" in BOXES[0][2], f"result {dialog.result()}, boxes {BOXES}")
    BOXES.clear()
    dialog.deleteLater()

    # the form's command line on a folder of Phoenix recordings, under auto, runs to the end
    phx = SCRATCH / "phx"
    shutil.rmtree(phx, ignore_errors=True)
    for site, (receiver, model, mapping) in phoenix_files_unit.RECEIVERS.items():
        phoenix_files_unit.write_recording(phx / site, receiver, model, mapping)
    shutil.rmtree(SCRATCH / "forms", ignore_errors=True)
    dialog = metadata_edit.NewSurveyDialog(SCRATCH / "forms", window)
    dialog.folder_edit.setText(str(phx))
    args = metadata_edit.new_survey_argv(state, dialog.values(), dialog.out_path())
    done = subprocess.run(args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600)
    instrument = (Survey.from_yaml(dialog.out_path()).instrument if dialog.out_path().is_file() else None)
    check("the form's command line on Phoenix recordings under auto exits 0 and makes a Phoenix survey",
          done.returncode == 0 and instrument == "phoenix" and "--dipole-length" not in args,
          f"exit {done.returncode}, instrument {instrument}, {(done.stdout + done.stderr).strip()[-300:]}")
    dialog.deleteLater()


def test_add_sites(app, window, check) -> None:
    """Add sites: refused with unsaved edits, asks with the folders, runs the re-run, reopens the survey."""
    path = make_survey()
    window.open_survey(path)
    pump(app)
    tab, runner = window.metadata_tab, window.state.runner
    jobs = len(runner.jobs)
    find(tab.table, "S02", "dipole_length_ex").setText("44")
    BOXES.clear()
    started = tab.add_sites()
    status = tab.status_label.text()
    check("Add sites with an unsaved edit starts no job, asks nothing and says to save first",
          started is False and len(runner.jobs) == jobs and BOXES == [] and "unsaved change(s)" in status
          and "Save survey.yaml" in status, f"started {started}, boxes {BOXES}, status {status!r}")
    find(tab.table, "S02", "dipole_length_ex").setText("48")
    before = path.read_bytes()
    ANSWERS[:] = [False]
    started = tab.add_sites()
    check("Add sites asks with S03 in the question and starts no job on No",
          started is False and len(runner.jobs) == jobs and len(BOXES) == 1
          and BOXES[0][:2] == ("question", "Add sites")
          and "S03" in BOXES[0][2] and "S01" not in BOXES[0][2], f"boxes {BOXES}")
    BOXES.clear()
    ANSWERS[:] = [True]
    started = tab.add_sites()
    job = runner.jobs[-1] if len(runner.jobs) > jobs else None
    want = metadata_edit.add_sites_argv(window.state)
    check("answered Yes, Add sites starts the re-run of new_survey.py, with no --force",
          started is True and job is not None and job.argv == want and "--force" not in job.argv
          and Path(job.argv[1]).name == "new_survey.py"
          and job.argv[2:] == [str(window.state.survey.data_root), "--name", "flow", "--out", str(path.resolve())],
          f"started {started}, argv {job.argv[2:] if job else None}")
    finished = wait_for(app, lambda: job is not None and job.status in ("done", "failed"), 180)
    pump(app)
    check("the Add sites job ends done", finished and job.status == "done",
          f"status {job.status if job else None}: " + " | ".join(job.output[-6:] if job else []))
    after = path.read_bytes()
    diff = changes(before, after)
    inserted = diff[0][1] if len(diff) == 1 and not diff[0][0] else []
    check("Add sites inserts S03's entry and changes no other line, comments kept",
          len(diff) == 1 and not diff[0][0] and inserted[:1] == ["  S03:\n"]
          and comment_texts(after.decode("utf-8")) == comment_texts(before.decode("utf-8")),
          f"changes {[(o, n[:2]) for o, n in diff]}")
    cell = find(tab.table, "S03", "dipole_length_ex")
    check("after the job the S03 row has editable cells", bool(cell.flags() & Qt.ItemIsEditable),
          f"flags {cell.flags()}")
    status = tab.status_label.text()
    check("the status line shows the script's added line", status.startswith("added 1 site(s): S03"), repr(status))
    jobs = len(runner.jobs)
    BOXES.clear()
    started = tab.add_sites()
    check("a second Add sites starts no job and says there is nothing to add",
          started is False and len(runner.jobs) == jobs and BOXES == []
          and tab.status_label.text() == "nothing to add: every site folder has an entry",
          f"started {started}, boxes {BOXES}, status {tab.status_label.text()!r}")
    write_b423(path.parent / "raw" / "S05" / f"{EPOCH}.B423", 41, "2.1", -31.9, 138.9, 200.0, EPOCH)
    BOXES.clear()
    ANSWERS[:] = [False]
    tab.add_sites()
    check("a folder S05 put there while the survey is open is named by the next Add sites",
          len(BOXES) == 1 and "S05" in BOXES[0][2], f"boxes {BOXES}, status {tab.status_label.text()!r}")
    gone = path.parent / "raw_not_connected"  # a data_root on a drive that is not connected
    path.write_bytes(path.read_bytes().replace((path.parent / "raw").as_posix().encode("utf-8"),
                                               gone.as_posix().encode("utf-8"), 1))
    window.open_survey(path)
    pump(app)
    before, jobs = path.read_bytes(), len(runner.jobs)
    BOXES.clear()
    ANSWERS[:] = [True]
    started = tab.add_sites()
    ANSWERS.clear()
    status = tab.status_label.text()
    check("Add sites with the data folder missing starts no job, asks nothing and says the folder was not found "
          "and what to do",
          started is False and len(runner.jobs) == jobs and BOXES == [] and path.read_bytes() == before
          and status.startswith(f"data folder {window.state.survey.data_root} not found: connect the drive, or "
                                f"correct data_root in survey.yaml"),
          f"started {started}, boxes {BOXES}, status {status!r}")


def test_check(app, window, check) -> None:
    """Check: one row per finding, the stops first, the command's text; a double click selects the site."""
    path = make_survey()
    write_b423(path.parent / "raw" / "S.4" / f"{EPOCH}.B423", 40, "2.1", -31.9, 138.9, 200.0, EPOCH)
    text = path.read_bytes().decode("utf-8")
    text = text.replace("    latitude: -31.6  # from the handheld GPS\n    longitude: 138.6\n",
                        "    latitude: -31.6  # from the handheld GPS\n", 1)
    path.write_bytes(text.encode("utf-8"))
    window.open_survey(path)
    pump(app)
    write_b423(path.parent / "raw" / "S06" / f"{EPOCH}.B423", 42, "2.1", -31.9, 138.9, 200.0, EPOCH)
    tab = window.metadata_tab
    found = tab.run_check()
    table = tab.check_table
    rows = [tuple(table.item(r, c).text() for c in range(4)) for r in range(table.rowCount())]
    names = [(level, site, name) for level, site, name, _message in rows]
    check("Check lists the folder S.4's site_name (STOP) first, then the folders S.4, S03 and S06 (put there "
          "after the survey was opened) with no entry and S02 with no position (WARN), one row each",
          names == [("STOP", "S.4", "site_name"), ("WARN", "S.4", "folder_without_entry"),
                    ("WARN", "S03", "folder_without_entry"), ("WARN", "S06", "folder_without_entry"),
                    ("WARN", "S02", "no_position")], str(names))
    done = subprocess.run([sys.executable, str(REPO / "scripts" / "check_survey.py"), str(path), "--all"], cwd=REPO,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    lines = done.stdout.strip().splitlines()
    want = [f"{level} {name}: {site}: {message}" for level, site, name, message in rows]
    check("each row reads as the line check_survey.py --all prints for it",
          lines[:len(want)] == want and len(found) == len(want), "\n".join(lines[:len(want)])[:400])
    caption = tab.check_label.text().splitlines()
    check("the caption holds the command's line on the usual dipoles and its count line",
          caption == lines[len(want):], f"caption {caption}, command {lines[len(want):]}")
    window.state.set_site(None)
    table.cellDoubleClicked.emit(next((r for r, row in enumerate(rows) if row[1] == "S03"), 0), 3)
    pump(app)
    selected = [tab.table.item(i.row(), 0).text() for i in tab.table.selectionModel().selectedRows()]
    check("a double click on S03's finding sets State.site and selects S03's row",
          window.state.site == "S03" and selected == ["S03"], f"site {window.state.site}, selected {selected}")
    window.open_survey(make_survey())  # another survey (here a new copy) opened in the same window
    pump(app)
    check("opening another survey empties and hides the Check list",
          table.rowCount() == 0 and table.isHidden() and tab.check_label.text() == "" and tab.check_label.isHidden(),
          f"{table.rowCount()} row(s), list hidden {table.isHidden()}, caption {tab.check_label.text()!r}")


def test_save_held(app, window, check) -> None:
    """Save of a survey.yaml that is read-only or held open: quick, nothing written, a message that says why."""
    path = make_survey()
    window.open_survey(path)
    pump(app)
    tab = window.metadata_tab
    for label in ("read-only", "held open by another program"):
        before = path.read_bytes()
        find(tab.table, "S02", "dipole_length_ex").setText("41")
        handle = None
        if label == "read-only":
            os.chmod(path, stat.S_IREAD)
        else:
            handle = open(path, "rb")
        BOXES.clear()
        started = time.time()
        try:
            saved = tab.save()
        finally:
            took = time.time() - started
            if handle is not None:
                handle.close()
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        said = BOXES[-1][2] if BOXES else ""
        check(f"Save of a survey.yaml {label}: under five seconds, nothing written, the box says why and what to do",
              saved is False and took < 5.0 and path.read_bytes() == before
              and "open in another program or read-only" in said and "save again" in said,
              f"save() {saved}, {took:.1f} s, box {said[-160:]!r}")
        find(tab.table, "S02", "dipole_length_ex").setText("48")


def test_swaps(app, window, check) -> None:
    """The two tick boxes: headers, tooltips, the S03 row, Save of a tick and an untick, the rebuild hint."""
    path = make_survey()
    (path.parent / "work" / "mth5").mkdir(parents=True)
    (path.parent / "work" / "mth5" / "S02.h5").write_bytes(b"")
    window.open_survey(path)
    pump(app)
    tab, table = window.metadata_tab, window.metadata_tab.table
    heads = {key: table.horizontalHeaderItem(COLUMNS.index(key)) for key in ("swap_e", "swap_h")}
    labels = {key: item.text() for key, item in heads.items()}
    check("the swap columns are headed Ex and Ey swapped and Hx and Hy swapped",
          labels == {"swap_e": "Ex and Ey swapped", "swap_h": "Hx and Hy swapped"}, str(labels))
    tips = {key: item.toolTip() for key, item in heads.items()}
    ok = all(tip.count(". ") == 1 and tip.endswith(".") and "press Save survey.yaml" in tip
             and "builds the site's data again by itself" in tip and "Rebuild archive" not in tip
             for tip in tips.values())
    ok = ok and "exchanges the samples of ex and ey" in tips["swap_e"] and "after the exchange" in tips["swap_e"]
    ok = ok and "exchanges the samples of hx and hy" in tips["swap_h"]
    check("each tooltip says in two sentences what ingest exchanges and that a tick and Save build the data again",
          ok, str(tips))
    s03 = [find(table, "S03", key) for key in ("swap_e", "swap_h")]
    check("the S03 boxes cannot be ticked and are greyed",
          all(not c.flags() & Qt.ItemIsUserCheckable and not c.flags() & Qt.ItemIsEnabled
              and c.foreground().color().name() == DISABLED for c in s03), str([c.flags() for c in s03]))

    def save_ticks(ticks: dict) -> tuple:
        before = path.read_bytes()
        for (site, key), state in ticks.items():
            find(table, site, key).setCheckState(Qt.Checked if state else Qt.Unchecked)
        saved = tab.save()
        pump(app)
        return saved, before, path.read_bytes(), tab.status_label.text()

    INGESTS.clear()
    saved, before, after, status = save_ticks({("S01", "swap_e"): True})
    diff = changes(before, after)
    lines = before.decode("utf-8").splitlines(keepends=True)
    at = lines.index("  S02:\n")  # the line after S01's last key
    new_lines = after.decode("utf-8").splitlines(keepends=True)
    check("a tick on S01 is saved as the one line swap_e: true at the end of S01's entry, nothing else",
          saved is True and diff == [([], ["    swap_e: true\n"])] and new_lines[at] == "    swap_e: true\n"
          and new_lines[:at] == lines[:at] and new_lines[at + 1:] == lines[at:], f"save() {saved}, changes {diff}")
    sites = yaml.safe_load(after.decode("utf-8"))["sites"]
    check("S01 reads swap_e true and S02 is as it was",
          Survey.from_yaml(path).site("S01").swap_e is True and "swap_e" not in sites["S02"]
          and "swap_h" not in sites["S01"], str(sites))
    check("a Save of a swap at S01, which has no archive, starts no job and says Saved 1 change at 1 site.",
          INGESTS == [] and status == "Saved 1 change at 1 site.", f"queued {INGESTS}, status {status!r}")
    BOXES.clear()
    saved, before, after, status = save_ticks({("S02", "swap_h"): True, ("S01", "swap_h"): True})
    diff = changes(before, after)
    check("a tick on S02's Hx and Hy box adds the one line swap_h: true, comments kept",
          saved is True and ([], ["    swap_h: true\n"]) in diff and len(diff) == 2
          and comment_texts(after.decode("utf-8")) == comment_texts(before.decode("utf-8"))
          and yaml.safe_load(after.decode("utf-8"))["sites"]["S02"].get("swap_h") is True,
          f"save() {saved}, changes {diff}")
    want = [window.state.python_exe, str(REPO / "scripts" / "ingest_site.py"), str(window.state.survey_yaml), "S02",
            "--force"]
    check("a Save of ticks at S01 (no archive) and S02 (archive) starts the one job ingest_site.py <survey.yaml> S02 "
          "--force and asks nothing",
          len(INGESTS) == 1 and INGESTS[0][2:] == want[2:]
          and Path(INGESTS[0][1]).resolve() == Path(want[1]).resolve() and BOXES == [],
          f"queued {INGESTS}, boxes {BOXES}")
    check("its status line says Saved. S02: applying the swap to its data ...",
          status == "Saved. S02: applying the swap to its data ...", repr(status))
    end_rebuild(app, window.state, "S02")
    check("after the job the status line says S02: swap applied. Process the site again for new results.",
          tab.status_label.text() == "S02: swap applied. Process the site again for new results.",
          repr(tab.status_label.text()))
    INGESTS.clear()
    saved, before, after, status = save_ticks({("S01", "swap_e"): False})
    diff = changes(before, after)
    check("unticking S01's box removes its swap_e line and nothing else",
          saved is True and diff == [(["    swap_e: true\n"], [])]
          and "swap_e" not in yaml.safe_load(after.decode("utf-8"))["sites"]["S01"], f"save() {saved}, changes {diff}")


def test_gain(app, window, check) -> None:
    """The electric gain of an EDL row with an archive: its tooltip, and the rebuild asked after a Save that changes it."""
    path = make_survey()
    text = path.read_bytes().decode("utf-8").replace("    elevation: 240.0\n", "    elevation: 240.0\n"
                                                     "    instrument: edl\n", 1)
    text += "  S02L:\n    derived_from: S02\n    sample_rate: 1.0\n"
    path.write_bytes(text.encode("utf-8"))
    (path.parent / "work" / "mth5").mkdir(parents=True)
    for site in ("S02", "S02L"):
        (path.parent / "work" / "mth5" / f"{site}.h5").write_bytes(b"")
    window.open_survey(path)
    pump(app)
    tab = window.metadata_tab
    derived = find(tab.table, "S02L", metadata_edit.ELECTRIC_GAIN)
    check("the electric gain of the derived EDL row S02L is greyed, cannot be edited and names S02's row",
          not derived.flags() & Qt.ItemIsEditable and derived.foreground().color().name() == DISABLED
          and derived.toolTip() == "S02L is derived from S02: its gain is set on S02's row",
          f"flags {derived.flags()}, tooltip {derived.toolTip()!r}")
    cell = find(tab.table, "S02", metadata_edit.ELECTRIC_GAIN)
    tip = cell.toolTip()
    check("the electric gain tooltip of S02, which has an archive, says an edit and Save build the data again",
          tip == "archive built with the gain shown: edit it and press Save survey.yaml, and the window builds the "
                 "site's data again by itself", repr(tip))
    INGESTS.clear()
    cell.setText("10")
    saved = tab.save()
    pump(app)
    status = tab.status_label.text()
    check("a Save that changed S02's electric gain starts one rebuild of S02 and says it applies the gain",
          saved is True and len(INGESTS) == 1 and INGESTS[0][3:] == ["S02", "--force"]
          and status == "Saved. S02: applying the electric gain to its data ...",
          f"save() {saved}, queued {INGESTS}, status {status!r}")
    end_rebuild(app, window.state, "S02")


def test_swap_rows(app, window, check) -> None:
    """The swap boxes of a derived, a burst and an observatory row: greyed, the value the site reads, a tooltip."""
    path = make_survey()
    text = path.read_bytes().decode("utf-8").replace("  S01:\n", "  S01:\n    swap_h: true\n", 1)
    text += ("  S01L:\n    derived_from: S01\n    sample_rate: 1.0\n"
             "  S01H:\n    bursts_of: S01\n    sample_rate: 24000\n"
             "  OBS:\n    instrument: intermagnet\n    sample_rate: 1.0\n    latitude: -32.3\n    longitude: 137.1\n")
    path.write_bytes(text.encode("utf-8"))
    window.open_survey(path)
    pump(app)
    table = window.metadata_tab.table
    for site, holder in (("S01L", "S01"), ("S01H", "S01"), ("OBS", None)):
        cells = {key: find(table, site, key) for key in ("swap_e", "swap_h")}
        reads = Survey.from_yaml(path).site(site)
        shown = {key: c.checkState() == Qt.Checked for key, c in cells.items()}
        tips = [c.toolTip() for c in cells.values()]
        check(f"the swap boxes of {site} are greyed, cannot be ticked, show the value {site} reads and their "
              f"tooltip names {holder or 'the observatory'}",
              all(not c.flags() & Qt.ItemIsUserCheckable and not c.flags() & Qt.ItemIsEnabled
                  and c.foreground().color().name() == DISABLED for c in cells.values())
              and shown == {"swap_e": reads.swap_e, "swap_h": reads.swap_h}
              and all(tip and (f"set on {holder}" in tip if holder else "observatory" in tip) for tip in tips),
              f"flags {[c.flags() for c in cells.values()]}, shown {shown}, tips {tips}")
    check("the burst row S01H shows the swap_h S01 holds", find(table, "S01H", "swap_h").checkState() == Qt.Checked,
          str(find(table, "S01H", "swap_h").checkState()))
    s01 = find(table, "S01", "swap_e")
    check("the recorded site S01 keeps boxes that can be ticked", bool(s01.flags() & Qt.ItemIsUserCheckable)
          and bool(s01.flags() & Qt.ItemIsEnabled), str(s01.flags()))
    check("the table holds no unsaved change", window.metadata_tab.pending() == {}, str(window.metadata_tab.pending()))


def test_rebuild(app, window, check) -> None:
    """Rebuild archive: when it is enabled, its question and the command it queues."""
    path = make_survey()
    path.write_bytes(path.read_bytes() + b"  S04:\n    latitude: -31.8\n    longitude: 138.8\n")
    mth5 = path.parent / "work" / "mth5"
    mth5.mkdir(parents=True)
    for site in ("S02", "S03", "S04"):
        (mth5 / f"{site}.h5").write_bytes(b"")
    (path.parent / "filters.yaml").write_text(yaml.safe_dump({"S02": NOTCH}), encoding="utf-8")
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    button = tab.rebuild_button
    state.set_site(None)
    enabled = {None: button.isEnabled()}
    for site in ("S01", "S02", "S03", "S04"):
        state.set_site(site)
        enabled[site] = button.isEnabled()
    check("Rebuild archive is enabled for S02 alone: not with no site, S01 (no archive), S03 (no entry), "
          "S04 (no raw data folder)",
          enabled == {None: False, "S01": False, "S02": True, "S03": False, "S04": False}, str(enabled))
    state.set_site("S02")
    state.runner._process = object()  # a job running, as the runner sees it
    state.runner.queue_changed.emit()
    while_running = button.isEnabled()
    INGESTS.clear()
    ANSWERS[:] = [True]
    index = tab.rebuild_archive()
    ANSWERS.clear()
    state.runner._process = None
    state.runner.queue_changed.emit()
    check("Rebuild archive is off while a job runs and starts nothing",
          not while_running and index is None and INGESTS == [], f"enabled {while_running}, queued {INGESTS}")
    find(tab.table, "S02", "swap_h").setCheckState(Qt.Checked)  # a tick not saved
    BOXES.clear()
    ANSWERS[:] = [True]
    index = tab.rebuild_archive()
    ANSWERS.clear()
    status = tab.status_label.text()
    check("Rebuild archive with a ticked box not saved starts nothing, asks nothing and says to save first",
          index is None and INGESTS == [] and BOXES == []
          and status == "1 unsaved change(s): press Save survey.yaml first, then Rebuild archive",
          f"index {index}, queued {INGESTS}, boxes {BOXES}, status {status!r}")
    find(tab.table, "S02", "swap_h").setCheckState(Qt.Unchecked)
    INGESTS.clear()
    BOXES.clear()
    ANSWERS[:] = [False]
    index = tab.rebuild_archive()
    check("answered No, Rebuild archive queues nothing", index is None and INGESTS == [], str(INGESTS))
    question = BOXES[-1] if BOXES else None
    check("the question names S02, says the archive is replaced and that the filtered variant is built again",
          question == ("question", "Rebuild archive", "Rebuild the archive of S02 from its raw data? The present "
                       "archive is replaced. Its filtered variant is built again from the new archive too."),
          str(question))
    ANSWERS[:] = [True]
    tab.rebuild_archive()
    want = [state.python_exe, str(REPO / "scripts" / "ingest_site.py"), str(state.survey_yaml), "S02", "--force"]
    check("answered Yes, the one command queued is ingest_site.py <survey.yaml> S02 --force",
          len(INGESTS) == 1 and INGESTS[0][0] == want[0] and Path(INGESTS[0][1]).resolve() == Path(want[1]).resolve()
          and INGESTS[0][2:] == want[2:], str(INGESTS))
    state.runner.jobs.append(metadata_edit_job("rebuild MTH5 S02", INGESTS[0] if INGESTS else []))
    tab._job_finished(len(state.runner.jobs) - 1, True)
    check("the status line reports the finished rebuild", tab.status_label.text() == "rebuilt S02.h5 from its raw data",
          repr(tab.status_label.text()))
    # the finished job refreshes the archive and dc level cells of S02 and keeps an unsaved edit of S01
    was = find(tab.table, "S01", "dipole_length_ex").text()
    find(tab.table, "S01", "dipole_length_ex").setText("44")
    (mth5 / "S02.h5").unlink()  # the archive as the job left it: here, none
    state.runner.jobs.append(metadata_edit_job("rebuild MTH5 S02", []))
    tab._job_finished(len(state.runner.jobs) - 1, True)
    cells = (find(tab.table, "S02", "archive").text(), find(tab.table, "S02", "dc level").text())
    edits = tab.pending()
    check("after a rebuild job the archive and dc level cells of S02 read the archive as it is, and the unsaved "
          "edit of S01 is kept", cells == ("no", "-") and edits == {"S01": {"dipole_length_ex": 44.0}},
          f"cells {cells}, unsaved {edits}")
    (mth5 / "S02.h5").write_bytes(b"")
    find(tab.table, "S01", "dipole_length_ex").setText(was)
    (path.parent / "filters.yaml").unlink()
    window.open_survey(path)
    pump(app)
    state.set_site("S02")
    BOXES.clear()
    tab.rebuild_archive()
    check("with no declared filters the question has no sentence on a variant",
          BOXES[-1][2] == "Rebuild the archive of S02 from its raw data? The present archive is replaced."
          if BOXES else False, str(BOXES))

    # the derived sites of S02: their archives are made from S02's and keep the old samples after a rebuild
    path.write_bytes(path.read_bytes() + b"  S02L:\n    derived_from: S02\n    sample_rate: 1.0\n"
                                         b"  S02D:\n    derived_from: S02\n    sample_rate: 1000\n"
                                         b"  S02SL:\n    derived_from: S02\n    sample_rate: 1.0\n"
                                         b"  S02X:\n    derived_from: S02\n    sample_rate: 1.0\n")
    for site in ("S02L", "S02D", "S02SL", "STK_A", "STK_B"):  # S02X has no archive
        (mth5 / f"{site}.h5").write_bytes(b"")
    # a time stack with S02 as a member, and a band stack formed at each run, which holds no old samples
    (path.parent / "stacks.yaml").write_text(
        "STK_A:\n  field: H\n  use: remote\n  method: time_mean\n  sample_rate: 1000.0\n  members: [S01, S02]\n"
        "  start: 2021-06-24 05:00\n  end: 2021-06-24 06:00\n"
        "STK_B:\n  field: H\n  use: base\n  method: band_mean\n  sample_rate: 1000.0\n  members: [S01, S02]\n",
        encoding="utf-8")
    window.open_survey(path)
    pump(app)
    state.set_site("S02")
    BOXES.clear()
    tab.rebuild_archive()
    then = ("the derived sites of S02 keep the old samples until they are built again, after the rebuild: "
            "S02L (python scripts/decimate_site.py survey.yaml S02 --rate 1), S02D (python scripts/diagonal_site.py "
            "survey.yaml S02, with the --sign it was built with if one was given), S02SL")
    check("the question of Rebuild archive names S02L, S02D and S02SL with the command for each kind, not S02X",
          bool(BOXES) and BOXES[-1][2].endswith(f"replaced.\n\nThen {then}.") and "S02X" not in BOXES[-1][2],
          str(BOXES[-1:]))
    find(tab.table, "S02", "swap_e").setCheckState(Qt.Checked)
    tab.save()
    pump(app)
    end_rebuild(app, state, "S02")
    status, tip = tab.status_label.text(), tab.status_label.toolTip()
    check("after the rebuild a Save of S02's swap started, the status line names S02L, S02D, S02SL and STK_A, and "
          "its tooltip their commands",
          status == "S02: swap applied. Process the site again for new results. S02L, S02D, S02SL and STK_A still "
                    "hold the old data."
          and "S02L: python scripts/decimate_site.py survey.yaml S02 --rate 1" in tip
          and "S02D: python scripts/diagonal_site.py survey.yaml S02" in tip
          and "STK_A: python scripts/build_stack.py survey.yaml --recipe STK_A --overwrite" in tip
          and "S02X" not in status + tip and "STK_B" not in status + tip, f"{status!r}, tooltip {tip!r}")
    (path.parent / "stacks.yaml").unlink()


def metadata_edit_job(label: str, argv: list[str]):
    """Return a finished job record as the runner keeps it."""
    from mt_workbench.gui.jobs import Job
    job = Job(label=label, argv=argv)
    job.status = "done"
    return job


def end_rebuild(app, state, site: str, ok: bool = True) -> None:
    """Play the end of a recorded Rebuild archive job of `site` as the runner reports it, then let the window react."""
    job = metadata_edit_job(f"rebuild MTH5 {site}", [])
    job.status = "done" if ok else "failed"
    state.runner.jobs.append(job)
    state.runner.job_finished.emit(len(state.runner.jobs) - 1, ok)
    pump(app)


def reset_rebuilds(tab) -> None:
    """Forget the rebuilds of a Save whose recorded job never ends, before the next part."""
    for name, value in (("_applying", None), ("_apply", [])):
        if hasattr(tab, name):
            setattr(tab, name, value)


def archived_survey(sites=("S01", "S02")) -> Path:
    """Write the survey of the module docstring with an empty archive file for each of `sites`; return survey.yaml."""
    path = make_survey()
    mth5 = path.parent / "work" / "mth5"
    mth5.mkdir(parents=True)
    for site in sites:
        (mth5 / f"{site}.h5").write_bytes(b"")
    return path


def test_apply_chain(app, window, check) -> None:
    """Two archived sites in one Save: one job after the other, a failure not stopping the next, the queue left alone."""
    path = archived_survey()
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    runner = state.runner
    for site in ("S01", "S02"):
        find(tab.table, site, "swap_e").setCheckState(Qt.Checked)
    saved = tab.save()
    pump(app, 0.5)
    first = [argv[3] for argv in INGESTS]
    check("a Save of ticks at two archived sites starts the job of S01 alone", saved is True and first == ["S01"],
          f"save() {saved}, sites queued {first}")
    # S01's job ends while a job of the Process tab's queue runs: the second waits for it, and the drain is kept
    runner._process, runner._draining = object(), True
    end_rebuild(app, state, "S01", ok=False)
    pump(app, 0.3)
    waiting = [argv[3] for argv in INGESTS]
    draining = runner._draining
    runner._process, runner._draining = None, False
    check("when S01's job fails while another job runs, S02's job waits and the runner keeps draining its queue",
          waiting == ["S01"] and draining is True, f"sites queued {waiting}, draining {draining}")
    other = metadata_edit_job("process_rr S03", [])
    runner.jobs.append(other)
    runner.job_finished.emit(len(runner.jobs) - 1, True)
    pump(app, 0.3)
    second = [argv[3] for argv in INGESTS]
    check("when that other job ends, S02's job starts", second == ["S01", "S02"], f"sites queued {second}")
    status = tab.status_label.text()
    check("meanwhile the status line says S01 was not applied and S02 is being applied",
          status == "S01: not applied. S02: applying the swap to its data ...", repr(status))
    end_rebuild(app, state, "S02")
    status, colour = tab.status_label.text(), tab.status_label.styleSheet()
    check("the last status line says S02 was applied and names the failed S01 in red with Rebuild archive",
          status == "S02: applied. S01: the change is saved but not in its data, and the console strip says why. "
                    "Select the site and press Rebuild archive to try again." and BAD_COLOUR in colour,
          f"{status!r}, style {colour!r}")
    check("no further job starts", [argv[3] for argv in INGESTS] == ["S01", "S02"], str(INGESTS))


def test_apply_report(app, window, check) -> None:
    """The last line of a Save of two sites: every site's derived sites and stacks, and Build MTH5 for a lost archive."""
    path = archived_survey(("S01", "S02", "S01L", "STK_A"))
    path.write_bytes(path.read_bytes() + b"  S01L:\n    derived_from: S01\n    sample_rate: 1.0\n")
    (path.parent / "stacks.yaml").write_text(
        "STK_A:\n  field: H\n  use: remote\n  method: time_mean\n  sample_rate: 1000.0\n  members: [S01, S03]\n"
        "  start: 2021-06-24 05:00\n  end: 2021-06-24 06:00\n", encoding="utf-8")
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    for site in ("S01", "S02"):
        find(tab.table, site, "swap_e").setCheckState(Qt.Checked)
    tab.save()
    pump(app, 0.3)
    end_rebuild(app, state, "S01")
    end_rebuild(app, state, "S02")
    status, tip = tab.status_label.text(), tab.status_label.toolTip()
    check("after a Save of S01 and S02 the last line names S01L and STK_A, the data S01 left old, and the tooltip "
          "their commands",
          status == "S01, S02: changes applied. Process the sites again for new results. S01L and STK_A still hold "
                    "the old data."
          and "S01L: python scripts/decimate_site.py survey.yaml S01 --rate 1" in tip
          and "STK_A: python scripts/build_stack.py survey.yaml --recipe STK_A --overwrite" in tip,
          f"{status!r}, tooltip {tip!r}")
    (path.parent / "stacks.yaml").unlink()
    # a failed job that left no archive: Rebuild archive is off, so the line sends the student to Build MTH5
    find(tab.table, "S02", "swap_h").setCheckState(Qt.Checked)
    tab.save()
    pump(app, 0.3)
    (path.parent / "work" / "mth5" / "S02.h5").unlink()
    end_rebuild(app, state, "S02", ok=False)
    status = tab.status_label.text()
    check("a failed rebuild that left S02 no archive says to press Build MTH5 on the Time Series tab",
          status == "S02: the change is saved but not in its data, and the console strip says why. Its data are "
                    "gone: select it on the Time Series tab and press Build MTH5.", repr(status))


def test_apply_lock(app, window, check) -> None:
    """A read of an archive in flight holds a Save's rebuild back, and a Save made meanwhile is refused."""
    path = archived_survey()
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    lock, reader = state.archive_lock, object()  # a window read in flight, as the segment store holds the lock
    lock.acquire(reader)
    try:
        find(tab.table, "S01", "swap_e").setCheckState(Qt.Checked)
        saved = tab.save()
        pump(app, 0.3)
        status = tab.status_label.text()
        check("a Save of S01's swap while a read of an archive holds the lock starts no rebuild yet and says it applies",
              saved is True and INGESTS == [] and status == "Saved. S01: applying the swap to its data ...",
              f"save() {saved}, queued {[argv[3] for argv in INGESTS]}, {status!r}")
        before = path.read_bytes()
        find(tab.table, "S02", "swap_e").setCheckState(Qt.Checked)
        saved = tab.save()
        pump(app, 0.2)
        status = tab.status_label.text()
        check("a Save of S02's swap while S01's rebuild waits, no job running, is refused and the file is as it was",
              saved is False and path.read_bytes() == before and INGESTS == []
              and status == "S02: not saved while the rebuilds of the last Save run. Wait for them to end, then press "
                            "Save survey.yaml again.", f"save() {saved}, {status!r}")
    finally:
        lock.release(reader)
    pump(app, 0.3)
    check("when the read ends, S01's rebuild starts", [argv[3] for argv in INGESTS] == ["S01"],
          f"sites queued {[argv[3] for argv in INGESTS]}")
    end_rebuild(app, state, "S01")
    find(tab.table, "S02", "swap_e").setCheckState(Qt.Unchecked)


def test_apply_burst(app, window, check) -> None:
    """A burst site, ingested with its recorded site's swap: marked when they differ, named after a Save."""
    import h5py
    path = archived_survey(("S01",))
    path.write_bytes(path.read_bytes() + b"  S01H:\n    bursts_of: S01\n    sample_rate: 24000\n")
    with h5py.File(path.parent / "work" / "mth5" / "S01H.h5", "w") as f5:  # bursts ingested with no exchange
        f5.create_group("Experiment/Surveys/flow/Stations/S01H/sr24000_0001").attrs["comments"] = "bursts: 2 s"
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    unmarked = ("S01H", "swap_e") not in tab.marks and "set on S01" in find(tab.table, "S01H", "swap_e").toolTip()
    find(tab.table, "S01", "swap_e").setCheckState(Qt.Checked)
    tab.save()
    pump(app, 0.3)
    cell = find(tab.table, "S01H", "swap_e")
    want = "S01H: ticked on S01's row, not in its data: select S01H and press Rebuild archive"
    check("the burst row S01H is unmarked while S01 is not ticked, and marked after a Save of S01's swap",
          unmarked and tab.marks.get(("S01H", "swap_e")) == want and cell.toolTip() == want
          and cell.background().color().name() == NOTICE_COLOUR, f"before {unmarked}, marks {tab.marks}")
    end_rebuild(app, state, "S01")
    status, tip = tab.status_label.text(), tab.status_label.toolTip()
    check("after S01's rebuild the status line names S01H, and its tooltip the command that builds it again",
          status == "S01: swap applied. Process the site again for new results. S01H still holds the old data."
          and "S01H: python scripts/ingest_site.py survey.yaml S01H --force" in tip, f"{status!r}, tooltip {tip!r}")


def test_apply_broken(app, window, check) -> None:
    """An archive file that does not open, as a job stopped while writing leaves it, is marked on its archive cell."""
    import h5py
    path = archived_survey(("S02",))  # an empty S02.h5: no HDF5 file
    window.open_survey(path)
    pump(app)
    tab = window.metadata_tab
    cell = find(tab.table, "S02", "archive")
    want = "S02: its data are incomplete. Select the site and press Rebuild archive."
    check("the archive cell of S02, whose file does not open, reads yes and is marked with what to press",
          cell.text() == "yes" and cell.toolTip() == want and cell.background().color().name() == NOTICE_COLOUR
          and tab.marks.get(("S02", "archive")) == want and ("S01", "archive") not in tab.marks,
          f"text {cell.text()!r}, tooltip {cell.toolTip()!r}, marks {tab.marks}")
    archive = path.parent / "work" / "mth5" / "S02.h5"
    archive.unlink()
    with h5py.File(archive, "w") as f5:
        f5.create_group("Experiment/Surveys/flow/Stations/S02/sr1000_0001").attrs["comments"] = "lemi423"
    tab._refresh_archive_cells("S02")
    cell = find(tab.table, "S02", "archive")
    check("once S02's archive opens, its archive cell is no longer marked",
          ("S02", "archive") not in tab.marks and cell.toolTip() == "", f"marks {tab.marks}")
    # a window read holds the file open with the HDF5 lock on: the table's read fails then, and is made again later
    lock, reader = window.state.archive_lock, object()
    held = h5py.File(archive, "r")
    lock.acquire(reader)
    try:
        tab._refresh_archive_cells("S02")
        during = dict(tab.marks)
    finally:
        held.close()
        lock.release(reader)
    pump(app, 0.3)
    check("an archive read while a window read holds it open is not marked incomplete, and is read when the lock "
          "is released", ("S02", "archive") not in during and ("S02", "archive") not in tab.marks
          and tab._recorded.get("S02") == {"swap_e": False, "swap_h": False},
          f"marks during {during}, after {tab.marks}, read {tab._recorded.get('S02')}")


def test_apply_waiting(app, window, check) -> None:
    """A site whose rebuild waits behind another's carries no mark that sends the student to Rebuild archive."""
    from mt_workbench.gui import archive_records
    real_read = archive_records.read_record
    archive_records.read_record = lambda path, survey_name, site: archive_records.ArchiveRecord(
        "-", archive_records.NO_RECORD, None, archive_records.NO_RECORD_TIP, False, False)
    try:
        path = archived_survey()
        window.open_survey(path)
        pump(app)
        tab, state = window.metadata_tab, window.state
        for site in ("S01", "S02"):
            find(tab.table, site, "swap_e").setCheckState(Qt.Checked)
        tab.save()
        pump(app, 0.3)
        cell = find(tab.table, "S02", "swap_e")
        check("while S01's rebuild runs, S02's box, ticked over unswapped data and waiting, has no mark",
              [argv[3] for argv in INGESTS] == ["S01"] and ("S02", "swap_e") not in tab.marks
              and cell.toolTip() == "", f"queued {[argv[3] for argv in INGESTS]}, marks {tab.marks}")
        end_rebuild(app, state, "S01")
        end_rebuild(app, state, "S02")
    finally:
        archive_records.read_record = real_read
        window.state.archive_records = archive_records.ArchiveRecords()  # the records the stand-in gave


def test_apply_cancel(app, window, check) -> None:
    """Cancel and Reset queue during a Save's first rebuild end the Save's rebuilds; another survey drops them too."""
    path = archived_survey()
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    runner = state.runner
    real_command = tab.rebuild_command
    tab.rebuild_command = lambda site: [sys.executable, "-c", "import time; time.sleep(60)"]
    RUN_INGESTS[0] = True
    try:
        for stop, key in (("Cancel", "swap_e"), ("Reset queue", "swap_h")):
            for site in ("S01", "S02"):
                find(tab.table, site, key).setCheckState(Qt.Checked)
            n_jobs = len(runner.jobs)
            tab.save()
            wait_for(app, lambda: runner.running, 30)
            if stop == "Cancel":
                runner.cancel()
            else:
                runner.reset()
            pump(app, 1.0)
            started = [job.label for job in runner.jobs[n_jobs if stop == "Cancel" else 0:]]
            status = tab.status_label.text()
            check(f"{stop} during S01's rebuild starts no rebuild of S02 and says both are not in their data",
                  not runner.running and not tab.applying() and "rebuild MTH5 S02" not in started
                  and status == "S01, S02: stopped, the change is saved but not in their data. Select each site and "
                                "press Rebuild archive to try again.",
                  f"running {runner.running}, jobs {started}, {status!r}")
    finally:
        tab.rebuild_command = real_command
        RUN_INGESTS[0] = False
        if runner.running:
            runner.cancel()
    # another survey opened during S01's rebuild: S02 is not built in it, and the first survey's S02 waits for nothing
    runner._cancelled = False  # as the start of a real job clears it; a recorded job starts none
    path = archived_survey()
    window.open_survey(path)
    pump(app)
    for site in ("S01", "S02"):
        find(tab.table, site, "swap_e").setCheckState(Qt.Checked)
    tab.save()
    pump(app, 0.3)
    other = make_wide()
    window.open_survey(other)
    pump(app)
    end_rebuild(app, state, "S01")
    pump(app, 0.3)
    check("another survey opened during S01's rebuild: its end starts no rebuild of S02 and ends the Save's rebuilds",
          [argv[3] for argv in INGESTS] == ["S01"] and not tab.applying(),
          f"sites queued {[argv[3] for argv in INGESTS]}, applying {tab.applying()}")


def test_apply_refused(app, window, check) -> None:
    """A Save that would build a site again is refused while a job runs, or with its raw data folder not found."""
    path = archived_survey(("S02",))
    window.open_survey(path)
    pump(app)
    tab, state = window.metadata_tab, window.state
    before = path.read_bytes()
    state.runner._process = object()  # a job running, as the runner sees it
    find(tab.table, "S02", "swap_e").setCheckState(Qt.Checked)
    find(tab.table, "S02", "dipole_length_ex").setText("44")
    saved = tab.save()
    pump(app)
    status, colour = tab.status_label.text(), tab.status_label.styleSheet()
    try:
        edits = tab.pending()
    except ValueError as exc:
        edits = str(exc)
    check("a Save with a swap pending at S02 while a job runs is refused in red, the file and the edits as they were",
          saved is False and path.read_bytes() == before and INGESTS == []
          and edits == {"S02": {"dipole_length_ex": 44.0, "swap_e": True}}
          and status == "S02: not saved while a job runs. Wait for it to end, then press Save survey.yaml again."
          and BAD_COLOUR in colour, f"save() {saved}, queued {INGESTS}, unsaved {edits}, {status!r}")
    find(tab.table, "S02", "swap_e").setCheckState(Qt.Unchecked)
    saved = tab.save()
    pump(app)
    # the job running is the window's own basemap fetch: the refusal names it
    fetch = metadata_edit_job("fetch_basemap (needs internet)", [])
    fetch.status = "running"
    state.runner.jobs.append(fetch)
    state.runner._current = len(state.runner.jobs) - 1
    find(tab.table, "S02", "swap_h").setCheckState(Qt.Checked)
    named = tab.save()
    pump(app)
    status = tab.status_label.text()
    find(tab.table, "S02", "swap_h").setCheckState(Qt.Unchecked)
    fetch.status = "done"
    state.runner._current = -1
    check("a Save refused while the basemap fetch runs names that job",
          named is False and status == "S02: not saved while the job fetch_basemap (needs internet) runs. Wait for it "
                                       "to end, then press Save survey.yaml again.", f"save() {named}, {status!r}")
    state.runner._process = None
    check("the same Save without the swap, while the job runs, writes the file and starts no job",
          saved is True and Survey.from_yaml(path).site("S02").dipole_length_ex == 44.0 and INGESTS == [],
          f"save() {saved}, queued {INGESTS}")
    # the raw data folder of S02 not found (a drive not connected) after the survey was opened
    raw = path.parent / "raw" / "S02"
    away = path.parent / "raw_S02_away"
    raw.rename(away)
    try:
        before = path.read_bytes()
        find(tab.table, "S02", "swap_h").setCheckState(Qt.Checked)
        saved = tab.save()
        pump(app)
        status = tab.status_label.text()
        check("with S02's raw data folder not found, a Save of its swap is refused and the file is as it was",
              saved is False and path.read_bytes() == before and INGESTS == []
              and status == "S02: not saved, the raw data folder is not found. Connect the drive, then press Save "
                            "survey.yaml again.", f"save() {saved}, queued {INGESTS}, {status!r}")
    finally:
        away.rename(raw)
    find(tab.table, "S02", "swap_h").setCheckState(Qt.Unchecked)


def write_lemi_pair(path: Path, n: int = 620_000) -> None:
    """Write a synthetic B423 file whose ex and ey records differ (a ramp and a falling ramp), 620 s by default.

    The Time Series tree lists a window with at least 10 minutes of samples.
    """
    from new_survey_unit import RECORD
    write_b423(path, 36, "2.1", -31.5, 138.5, 200.0, EPOCH, n=n)
    raw = path.read_bytes()
    records = np.frombuffer(raw[1024:], dtype=RECORD).copy()
    records["Ex"] = np.arange(n) * 3
    records["Ey"] = 100000 - np.arange(n) * 7
    path.write_bytes(raw[:1024] + records.tobytes())


def archive_e(path: Path) -> dict:
    """Return the ex and ey samples of S01's first run in the archive, read with h5py."""
    import h5py
    with h5py.File(path, "r", locking=False) as archive:
        run = archive["Experiment/Surveys/real/Stations/S01/sr1000_0001"]
        return {comp: np.array(run[comp]) for comp in ("ex", "ey")}


def test_apply_real(app, window, check) -> None:
    """One rebuild run for real: the mark, no needless job, the exchanged samples in the archive and the window."""
    import h5py
    try:
        from mt_workbench.ingest import recorded_swaps
    except ImportError:  # the function this part tests is missing
        recorded_swaps = None
    root = SCRATCH / "real"
    shutil.rmtree(root, ignore_errors=True)
    write_lemi_pair(root / "raw" / "S01" / f"{EPOCH}.B423")
    (root / "work").mkdir(parents=True)
    path = root / "survey.yaml"
    text = (f"name: real\ninstrument: lemi423\nsample_rate: 1000\ndata_root: {(root / 'raw').as_posix()}\n"
            f"workspace: {(root / 'work').as_posix()}\ndefaults:\n  dipole_length_ex: 50.0\n  dipole_length_ey: 50.0\n"
            f"  azimuth_ex: 0.0\n  azimuth_ey: 90.0\nsites:\n  S01:\n    latitude: -31.5\n    longitude: 138.5\n")
    path.write_bytes(text.encode("utf-8"))
    done = subprocess.run([sys.executable, str(REPO / "scripts" / "ingest_site.py"), str(path), "S01"], cwd=REPO,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    archive = root / "work" / "mth5" / "S01.h5"
    if done.returncode != 0 or not archive.is_file():
        check("the first ingest of the synthetic file builds S01.h5", False, (done.stdout + done.stderr)[-400:])
        return
    was = archive_e(archive)
    tab, state = window.metadata_tab, window.state

    # swap_e typed into the file by hand over the unswapped archive: marked; unticked and saved: no job
    path.write_bytes(text.replace("    longitude: 138.5\n", "    longitude: 138.5\n    swap_e: true\n").encode("utf-8"))
    window.open_survey(path)
    pump(app)
    marks = dict(getattr(tab, "marks", {}))
    cell = find(tab.table, "S01", "swap_e")
    check("a swap_e typed by hand over an unswapped archive marks the box: ticked in survey.yaml, not in the data",
          marks.get(("S01", "swap_e")) == "ticked in survey.yaml, not in the data: select the site and press Rebuild "
                                         "archive"
          and cell.toolTip() == marks.get(("S01", "swap_e")) and cell.background().color().name() == NOTICE_COLOUR
          and ("S01", "swap_h") not in marks, f"marks {marks}, tooltip {cell.toolTip()!r}")
    cell.setCheckState(Qt.Unchecked)
    saved = tab.save()
    pump(app, 0.5)
    marks = dict(getattr(tab, "marks", {}))
    check("unticking it and saving starts no job, the file now equal to the archive, and the mark goes",
          saved is True and INGESTS == [] and tab.status_label.text() == "Saved 1 change at 1 site."
          and marks == {}, f"save() {saved}, queued {INGESTS}, status {tab.status_label.text()!r}, marks {marks}")

    # S01 shown in the Time Series tab, then ticked and saved: the job runs for real
    tree = window.timeseries_tab.tree
    tree.refresh_site("S01", expand=True)
    wait_for(app, lambda: bool(tree.window_items("S01")), 30)
    items = tree.window_items("S01")
    if not items:
        check("the Time Series tree lists a window of S01", False, "no window read")
        return
    start, end = items[0].data(0, WINDOW_ROLE)
    state.set_selection("S01", start, end)
    wait_for(app, lambda: window.timeseries_tab.segment is not None, 60)
    shown = window.timeseries_tab.segment
    if shown is None:
        check("the Time Series tab shows S01 before the Save", False, "no segment drawn")
        return
    old = {c: shown.arrays[c] + shown.offsets[c] for c in ("ex", "ey")}
    INGESTS.clear()
    RUN_INGESTS[0] = True
    try:
        find(tab.table, "S01", "swap_e").setCheckState(Qt.Checked)
        saved = tab.save()
        status = tab.status_label.text()
        # while the job writes the archive the window reads it as absent, and the tab's load says why once the
        # store's computation for the window shown before has ended
        building = "could not load the window: S01: being built, wait for the job to end"
        wait_for(app, lambda: window.timeseries_tab.hint_label.text() == building or not state.runner.running, 120)
        during = (state.runner.running, state.has_archive("S01"), window.timeseries_tab.hint_label.text())
        row = tree.site_items()[[item.text(0) for item in tree.site_items()].index("S01")]
        row_during = [row.child(i).text(0) for i in range(row.childCount())]
        finished = wait_for(app, lambda: not state.runner.running and not getattr(tab, "applying", lambda: False)(),
                            300)
        pump(app, 0.5)
        wait_for(app, lambda: window.timeseries_tab.segment is not None and window.timeseries_tab.segment is not shown,
                 60)
        idle = wait_for(app, lambda: not state.segment_store.busy and not state.archive_lock.busy, 60)
    finally:
        RUN_INGESTS[0] = False
    job = next((j for j in reversed(state.runner.jobs) if j.label == "rebuild MTH5 S01"), None)
    check("the Save starts the rebuild of S01 and says so", saved is True and job is not None
          and status == "Saved. S01: applying the swap to its data ...", f"save() {saved}, status {status!r}")
    check("while the job runs S01 has no archive for the window, and the Time Series tab's load of its window says "
          "it is being built",
          during[0] is True and during[1] is False
          and during[2] == building,
          f"running {during[0]}, has_archive {during[1]}, hint {during[2]!r}")
    check("while the job runs the Time Series tree row of S01 says it is being built",
          row_during == ["S01: being built, wait for the job to end"], str(row_during))
    check("the job ends with exit 0", finished and job is not None and job.exit_code == 0,
          f"finished {finished}, exit {job.exit_code if job else None}, "
          f"{' | '.join((job.output if job else [])[-3:])}")
    now = archive_e(archive) if idle else {"ex": np.zeros(0), "ey": np.zeros(0)}  # read when the window holds none
    check("the archive's ex samples are its former ey samples, and its ey samples its former ex",
          now["ex"].shape == was["ey"].shape and np.array_equal(now["ex"], was["ey"])
          and np.array_equal(now["ey"], was["ex"]),
          f"ex {now['ex'][:3]} (former ey {was['ey'][:3]}), ey {now['ey'][:3]} (former ex {was['ex'][:3]})")
    with h5py.File(archive, "r", locking=False) as f5:
        comment = f5["Experiment/Surveys/real/Stations/S01/sr1000_0001"].attrs.get("comments")
    comment = comment.decode() if isinstance(comment, bytes) else str(comment)
    recorded = recorded_swaps(archive, "real", "S01") if recorded_swaps else None
    check("the run comment records the swap, and recorded_swaps reads it",
          "swap_e: ex and ey exchanged" in comment and recorded == {"swap_e": True, "swap_h": False},
          f"recorded {recorded}")
    marks = dict(getattr(tab, "marks", {}))
    check("after the job the box is not marked and the status line says S01: swap applied. Process the site again "
          "for new results.",
          ("S01", "swap_e") not in marks
          and tab.status_label.text() == "S01: swap applied. Process the site again for new results.",
          f"marks {marks}, status {tab.status_label.text()!r}")
    seg = window.timeseries_tab.segment
    new = {c: seg.arrays[c] + seg.offsets[c] for c in ("ex", "ey")} if seg is not None else None
    check("the data the Time Series tab holds for S01 are the exchanged ones",
          seg is not None and seg is not shown and seg.station == "S01" and new["ex"].shape == old["ey"].shape
          and np.allclose(new["ex"], old["ey"], rtol=1e-5) and np.allclose(new["ey"], old["ex"], rtol=1e-5),
          "no new segment" if new is None else f"ex {new['ex'][:2]} (former ey {old['ey'][:2]})")

    # a rebuild that fails: unticked and saved, the job exits 3; red line, the box as saved, the mark of the data
    real_command = tab.rebuild_command
    RUN_INGESTS[0] = True
    tab.rebuild_command = lambda site: [sys.executable, "-c", "import sys; print('stopped'); sys.exit(3)"]
    try:
        find(tab.table, "S01", "swap_e").setCheckState(Qt.Unchecked)
        saved = tab.save()
        pump(app, 0.5)
        wait_for(app, lambda: not state.runner.running and not getattr(tab, "applying", lambda: False)(), 60)
        pump(app, 0.3)
    finally:
        tab.rebuild_command = real_command
        RUN_INGESTS[0] = False
    status, colour = tab.status_label.text(), tab.status_label.styleSheet()
    cell = find(tab.table, "S01", "swap_e")
    marks = dict(getattr(tab, "marks", {}))
    check("a rebuild that exits 3 gives a red line: saved but not in the data, press Rebuild archive",
          saved is True and status == "S01: the change is saved but not in its data, and the console strip says why. "
                                      "Select the site and press Rebuild archive to try again."
          and BAD_COLOUR in colour, f"save() {saved}, {status!r}, style {colour!r}")
    check("the box stays as saved, unticked, and is marked: exchanged in the data, not ticked in survey.yaml",
          cell.checkState() == Qt.Unchecked and Survey.from_yaml(path).site("S01").swap_e is False
          and marks.get(("S01", "swap_e")) == "not ticked in survey.yaml, exchanged in the data: select the site "
                                              "and press Rebuild archive"
          and cell.background().color().name() == NOTICE_COLOUR, f"marks {marks}")

    # a raw file that cannot be read: the rebuild fails before it deletes the archive, which stays as it was
    raw_file = root / "raw" / "S01" / f"{EPOCH}.B423"
    raw_bytes = raw_file.read_bytes()
    wait_for(app, lambda: not state.segment_store.busy, 60)
    before = archive.stat()
    raw_file.write_bytes(raw_bytes[:100])
    try:
        done = subprocess.run([sys.executable, str(REPO / "scripts" / "ingest_site.py"), str(path), "S01", "--force"],
                              cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=600)
    finally:
        raw_file.write_bytes(raw_bytes)
    after = archive.stat() if archive.exists() else None
    check("a rebuild whose raw file cannot be read exits other than 0 and keeps the archive it was to replace",
          done.returncode != 0 and after is not None and (after.st_ino, after.st_mtime_ns, after.st_size)
          == (before.st_ino, before.st_mtime_ns, before.st_size),
          f"exit {done.returncode}, archive {'kept' if after else 'gone'}, {done.stderr.strip().splitlines()[-1:]}")

    # the pieces of the other recorders: a Phoenix run read exchanged, a burst run's swap_h, a mention that is none
    from mt_workbench.ingest import PHOENIX_SWAP_E_NOTE
    pieces = root / "pieces.h5"
    comments = {"sr150_0001": f"phoenix: receiver 1; {PHOENIX_SWAP_E_NOTE}; dc level (median V, rail %): ex 0",
                "sr24000_0002": "bursts: 2 s every 30 s; swap_h: hx and hy exchanged, each with the filter chain",
                "sr150_0003": "flip_h: hy negated, after swap_h: hx and hy exchanged"}
    with h5py.File(pieces, "w") as f5:
        station = f5.create_group("Experiment/Surveys/real/Stations/P01")
        for run, comment in comments.items():
            station.create_group(run).attrs["comments"] = comment
    with h5py.File(root / "mention.h5", "w") as f5:
        f5.create_group("Experiment/Surveys/real/Stations/P01/sr150_0001").attrs["comments"] = comments["sr150_0003"]
    got = (recorded_swaps(pieces, "real", "P01"), recorded_swaps(root / "mention.h5", "real", "P01")) \
        if recorded_swaps else None
    check("recorded_swaps reads a Phoenix swap_e piece and a burst swap_h piece, and no swap in a mere mention",
          got == ({"swap_e": True, "swap_h": True}, {"swap_e": False, "swap_h": False}), str(got))


def test_apply_drops(app, window, check) -> None:
    """What the window holds of a site is dropped when a job builds it, with no survey reopened in between."""
    from mt_workbench.gui.jobs import Job
    path = SCRATCH / "real" / "survey.yaml"
    if not (SCRATCH / "real" / "work" / "mth5" / "S01.h5").is_file():
        check("the archive of test_apply_real is there for this part", False, "no S01.h5")
        return
    window.open_survey(path)
    pump(app)
    state, runner, store = window.state, window.state.runner, window.state.segment_store
    tree = window.timeseries_tab.tree
    tree.refresh_site("S01", expand=True)
    wait_for(app, lambda: bool(tree.window_items("S01")), 30)
    items = tree.window_items("S01")
    if not items:
        check("the Time Series tree lists a window of S01", False, "no window read")
        return
    state.set_selection("S01", *items[0].data(0, WINDOW_ROLE))

    def loaded(old=None):
        wait_for(app, lambda: store.segment is not None and store.segment is not old and not store.busy, 60)
        return store.segment

    def ended(label: str, argv: list, ok: bool) -> None:
        job = Job(label=label, argv=argv)
        job.status = "done" if ok else "failed"
        runner.jobs.append(job)
        runner.job_finished.emit(len(runner.jobs) - 1, ok)
        pump(app, 0.2)

    ingest = [sys.executable, str(REPO / "scripts" / "ingest_site.py"), str(path), "S01", "--force"]
    held = loaded()
    ended("rebuild MTH5 S01", ingest, True)  # the Rebuild archive button's job, ended well
    after = loaded(held)
    check("after a Rebuild archive job of S01 that ended well, the window loads S01's window again",
          held is not None and after is not None and after is not held, f"held {held is not None}, new {after is not held}")
    # a job of S01 starts: the window drops the segment at once, and S01 reads as having no archive
    job = Job(label="rebuild MTH5 S01", argv=ingest)
    job.status = "running"
    runner.jobs.append(job)
    runner._current, runner._process = len(runner.jobs) - 1, object()
    try:
        runner.job_started.emit(runner._current)
        pump(app, 0.2)
        during = (store.segment, state.has_archive("S01"))
    finally:
        runner._process, runner._current = None, -1
        job.status = "done"
    check("when a job of S01 starts, the segment store drops S01's data", during == (None, False),
          f"segment held {during[0] is not None}, has_archive {during[1]}")
    state.archive_changed.emit("S01")
    held = loaded()
    ended("rebuild MTH5 S01", [], False)  # a rebuild that failed: the window drops what it held as well
    after = loaded(held)
    check("after a rebuild of S01 that failed, the window loads S01's window again",
          held is not None and after is not None and after is not held, f"new {after is not held}")
    # the Cross-powers tab's windows and stores of S01
    cross = window.crosspower_tab
    cross._windows["S01"] = ["a window"]
    cross.store, cross.store_key, cross.store_info = object(), ("S01", "S02", "store"), {"n": 1}
    state.archive_changed.emit("S01")
    check("a new archive of S01 drops the Cross-powers tab's windows and store of S01",
          "S01" not in cross._windows and cross.store is None and cross.store_key is None,
          f"windows {list(cross._windows)}, store key {cross.store_key}")


def test_apply_order(app, window, check) -> None:
    """A job of the Run queue the runner starts when a Save's rebuild ends runs before the next rebuild."""
    from mt_workbench.gui.jobs import Job
    path = archived_survey()
    window.open_survey(path)
    pump(app)
    tab, runner = window.metadata_tab, window.state.runner
    runner.reset()
    for site in ("S01", "S02"):
        find(tab.table, site, "swap_e").setCheckState(Qt.Checked)
    tab.save()
    pump(app, 0.3)
    queued = runner.add("process_rr S03", [sys.executable, "-c", "import time; time.sleep(3)"])
    job = Job(label="rebuild MTH5 S01", argv=[])
    job.status = "running"
    runner.jobs.append(job)
    runner._current, runner._process = len(runner.jobs) - 1, object()
    runner._draining, runner._cancelled = True, False
    runner._on_finished(0, None)  # S01's rebuild ends as the runner sees it: the drained queue starts its job
    pump(app, 0.5)
    first = ([argv[3] for argv in INGESTS], runner.running)
    wait_for(app, lambda: runner.jobs[queued].status in ("done", "failed"), 30)
    pump(app, 0.3)
    check("when S01's rebuild ends while Run queue drains, the queued job runs first and S02's rebuild after it",
          first == (["S01"], True) and [argv[3] for argv in INGESTS] == ["S01", "S02"],
          f"at the end of S01: queued {first[0]}, a job running {first[1]}; after: {[argv[3] for argv in INGESTS]}")
    end_rebuild(app, window.state, "S02")
    runner._draining = False


def test_site_column(app, window, check) -> None:
    """The site column stays at the left edge, in step with the rows, the sort and the selection."""
    path = make_wide()
    window.resize(1400, 900)
    window.show()
    window.open_survey(path)
    window.tabs.setCurrentWidget(window.metadata_tab)
    pump(app, 0.5)
    tab, state = window.metadata_tab, window.state
    table = tab.table
    fixed = getattr(tab, "site_column", None)

    def in_line(label: str) -> None:
        bad, n = [], 0
        for y in range(2, table.viewport().height(), 6):
            row = table.rowAt(y)
            if row < 0:
                continue
            n += 1
            on_top = table.childAt(table.viewport().mapTo(table, QPoint(3, y)))
            index = (fixed.indexAt(fixed.viewport().mapFromGlobal(table.viewport().mapToGlobal(QPoint(3, y))))
                     if fixed is not None else None)
            shown = index.data() if index is not None and index.isValid() else None
            if fixed is None or on_top is not fixed.viewport() or shown != table.item(row, 0).text():
                bad.append((y, table.item(row, 0).text(), shown))
        check(f"{label}: the site of each row is read at the left edge, at the height of its row",
              n > 10 and not bad, f"{n} points, first wrong {bad[:3]}")

    bar = table.horizontalScrollBar()
    bar.setValue(bar.maximum())
    pump(app)
    check("the table scrolls sideways and is scrolled fully to the right", bar.maximum() > 0
          and bar.value() == bar.maximum(), f"value {bar.value()} of {bar.maximum()}")
    in_line("scrolled fully to the right")
    table.verticalScrollBar().setValue(table.verticalScrollBar().maximum() // 2)
    pump(app)
    check("the table scrolls down", table.verticalScrollBar().value() > 0, str(table.verticalScrollBar().value()))
    in_line("scrolled to the middle of its rows")
    table.setRowHeight(table.rowAt(10), 70)
    pump(app)
    in_line("with one row made taller")
    table.sortByColumn(COLUMNS.index("latitude"), Qt.DescendingOrder)
    pump(app)
    in_line("sorted by latitude")
    header = fixed.horizontalHeader() if fixed is not None else None
    if header is not None:
        QTest.mouseClick(header.viewport(), Qt.LeftButton, pos=QPoint(header.sectionViewportPosition(0) + 5,
                                                                      header.height() // 2))
        pump(app)
    order = [table.item(r, 0).text() for r in range(table.rowCount())]
    check("a click on the fixed column's header sorts the table by site", order == sorted(order), str(order[:5]))
    in_line("sorted by site")
    row = table.rowAt(table.viewport().height() // 2)
    table.selectRow(row)
    pump(app)
    check("the fixed column shows the row the table selects",
          fixed is not None and fixed.selectionModel().isRowSelected(row, fixed.rootIndex())
          and state.site == table.item(row, 0).text(), f"row {row}, site {state.site}")
    other = table.rowAt(40)
    if fixed is not None:
        QTest.mouseClick(fixed.viewport(), Qt.LeftButton, pos=fixed.visualRect(fixed.model().index(other, 0)).center())
        pump(app)
    selected = [i.row() for i in table.selectionModel().selectedRows()]
    check("a click in the fixed column selects that row of the table and sets State.site",
          selected == [other] and state.site == table.item(other, 0).text(),
          f"selected {selected}, wanted {other}, site {state.site}")
    edits = tab.pending()
    check("after the scrolling, the sorts and the selection the table holds no unsaved change", edits == {},
          str(edits))
    site = table.item(other, 0).text()
    before = path.read_bytes()
    find(table, site, "dipole_length_ey").setText("47")
    saved = tab.save()
    pump(app)
    diff = changes(before, path.read_bytes())
    lines = before.decode("utf-8").splitlines(keepends=True)
    head = lines.index(f"  {site}:\n")
    check("an edit of that row after the sort is saved into its own site's entry",
          saved is True and diff == [([], ["    dipole_length_ey: 47.0\n"])]
          and Survey.from_yaml(path).site(site).dipole_length_ey == 47.0
          and yaml.safe_load(path.read_bytes().decode("utf-8"))["sites"][site].get("dipole_length_ey") == 47.0,
          f"save() {saved}, {site} at line {head}, changes {diff}")

    # the current cell is never under the fixed column, wherever the table is scrolled
    bar = table.horizontalScrollBar()
    width0 = table.columnWidth(0)
    row = table.rowAt(table.viewport().height() // 2)
    covered = []
    for value in sorted({0, bar.maximum() // 3, bar.maximum() // 2, bar.maximum()}):
        for column in range(1, table.columnCount()):
            bar.setValue(value)
            table.setCurrentCell(row, column)
            app.processEvents()
            if table.columnViewportPosition(column) < width0:
                covered.append((value, COLUMNS[column], table.columnViewportPosition(column)))
    check("with the table scrolled anywhere, a cell made current by a click or by the program is clear of the "
          "fixed column", not covered, f"site column {width0} px, covered (scroll, column, x) {covered[:4]}")
    bar.setValue(bar.maximum())
    table.setCurrentCell(row, table.columnCount() - 1)
    table.setFocus()
    covered = []
    for _ in range(table.columnCount() - 2):
        QTest.keyClick(table, Qt.Key_Left)
        app.processEvents()
        column = table.currentColumn()
        if table.columnViewportPosition(column) < width0:
            covered.append((COLUMNS[column], table.columnViewportPosition(column)))
    check("moving left with the keyboard from the last column, the current cell is never under the fixed column",
          not covered and table.currentColumn() == 1, f"current {table.currentColumn()}, covered {covered[:4]}")

    # the site column is widened by dragging its header edge
    header = fixed.horizontalHeader() if fixed is not None else None
    if header is not None:
        edge, y = header.sectionSize(0), header.height() // 2

        def mouse(kind, x: int, buttons) -> None:
            point = QPoint(x, y)
            QApplication.sendEvent(header.viewport(), QMouseEvent(
                kind, QPointF(point), QPointF(header.viewport().mapToGlobal(point)), Qt.LeftButton, buttons,
                Qt.NoModifier))

        mouse(QEvent.MouseButtonPress, edge - 2, Qt.LeftButton)
        mouse(QEvent.MouseMove, edge + 38, Qt.LeftButton)
        mouse(QEvent.MouseButtonRelease, edge + 38, Qt.NoButton)
        pump(app)
        widths = (header.sectionSize(0), table.columnWidth(0), fixed.width())
        check("a drag of the site column's header edge widens it by 40 px, and the fixed column and the table "
              "agree on the width", widths == (edge + 40,) * 3, f"before {edge}, after {widths}")
        bar.setValue(bar.maximum() // 2)
        pump(app)
        in_line("after the site column is widened")
    window.hide()


class Openings:
    """Count the Metadata tab's openings of the HDF5 files of one folder, by file stem, while in a with block.

    An opening through `h5py.File` counts when the Metadata tab's module
    (gui/tabs/metadata.py) is on the call stack; the other tabs' reads of
    the same files, such as the window bars' spans and the Stacks chart's
    runs, are left out.
    """

    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.stems: list[str] = []

    def __enter__(self) -> "Openings":
        import h5py
        self._real = h5py.File
        outer = self

        class Counted(h5py.File):
            def __init__(self, name, *args, **kwargs):
                if isinstance(name, (str, Path)) and Path(name).resolve().parent == outer.folder \
                        and outer.from_tab():
                    outer.stems.append(Path(name).stem)
                super().__init__(name, *args, **kwargs)

        h5py.File = Counted
        return self

    def __exit__(self, *exc) -> None:
        import h5py
        h5py.File = self._real

    @staticmethod
    def from_tab() -> bool:
        """Return whether the Metadata tab's module is on the call stack."""
        frame = sys._getframe(1)
        while frame is not None:
            if Path(frame.f_code.co_filename).parts[-2:] == ("tabs", "metadata.py"):
                return True
            frame = frame.f_back
        return False

    def take(self) -> dict[str, int]:
        """Return the openings by site since the last call, and start counting again."""
        out = {stem: self.stems.count(stem) for stem in sorted(set(self.stems))}
        self.stems.clear()
        return out


KEPT_COMMENTS = {
    "S01": {"sr1000_0001": "dc level (median counts, rail %): hx +4.300e+07 0.10 ok, ex +2.000e+07 2.00 saturated?",
            "sr1000_0002": "lemi423; dc level (median counts, rail %): hx +4.100e+07 0.10 ok, ex +2.100e+07 0.05 ok"},
    "S02": {"sr1000_0001": "swap_e: ex and ey exchanged at ingest; dc level (median counts, rail %): "
                           "ex +1.600e+09 0.00 open input?, hx +3.000e+07 0.10 ok"},
}
# the dc level cell each archive must give: text, sort key, text colour
KEPT_CELLS = {"S01": ("hx ok 4.20e7, ex saturated? 2.00e7 in 1 of 2 runs", 1, NOTICE_COLOUR),
              "S02": ("ex open input? 1.60e9, hx ok 3.00e7", 0, BAD_COLOUR)}


def write_archive(path: Path, site: str, comments: dict) -> None:
    """Write an archive of `site` in the survey "flow" whose runs carry `comments`, in place of any file there."""
    import h5py
    if path.exists():
        path.unlink()
    with h5py.File(path, "w") as f5:
        station = f5.create_group(f"Experiment/Surveys/flow/Stations/{site}")
        station.create_group("Transfer_Functions")
        for run, text in comments.items():
            station.create_group(run).attrs["comments"] = text


def test_kept_records(app, window, check) -> None:
    """Each archive is opened once per fill and kept while unchanged; the cells equal what the readers give."""
    from mt_workbench.dclevel import counts_text, recorded_levels
    from mt_workbench.ingest import recorded_swaps
    path = archived_survey()
    mth5 = path.parent / "work" / "mth5"
    for site, comments in KEPT_COMMENTS.items():
        write_archive(mth5 / f"{site}.h5", site, comments)
    tab, state = window.metadata_tab, window.state
    with Openings(mth5) as opened:
        window.open_survey(path)
        pump(app)
        first = opened.take()
        check("opening the survey fills the table with each archive opened once",
              first == {"S01": 1, "S02": 1}, f"openings {first}")
        tab.reload()
        second = opened.take()
        check("a second fill of the table, no file changed, opens no archive", second == {}, f"openings {second}")
        # the cells against what recorded_levels and recorded_swaps read from the same files
        wrong = []
        for site in ("S01", "S02"):
            archive = mth5 / f"{site}.h5"
            item = find(tab.table, site, "dc level")
            levels = recorded_levels(archive, "flow", site)
            tip = ["raw DC level recorded at ingest, per run and channel:"] + [
                f"{run} {row['channel']}: median {counts_text(row['median_counts'])} counts, rail "
                f"{100 * row['rail_fraction']:.2f} %, {row['verdict']}" for run, rows in levels.items() for row in rows]
            got = (item.text(), item.sort_key(), item.foreground().color().name(), item.toolTip())
            want = (*KEPT_CELLS[site], "\n".join(tip))
            if got != want:
                wrong.append((site, got, want))
            swaps = recorded_swaps(archive, "flow", site)
            for key in ("swap_e", "swap_h"):
                ticked = find(tab.table, site, key).checkState() == Qt.Checked
                if ((site, key) in tab.marks) != (swaps[key] != ticked):
                    wrong.append((site, key, swaps[key], ticked, sorted(tab.marks)))
        check("the dc level cells (text, sort key, colour, tooltip) and the swap marks of S01 and S02 equal what "
              "recorded_levels and recorded_swaps read", not wrong and ("S02", "swap_e") in tab.marks,
              f"differences {wrong}, marks {sorted(tab.marks)}")
        # a Save of a swap equal to what the archive records: no rebuild, and its reopening opens no archive
        find(tab.table, "S02", "swap_e").setCheckState(Qt.Checked)
        opened.take()
        saved = tab.save()
        pump(app, 0.3)
        reopened = opened.take()
        check("a Save of S02's swap equal to its data starts no rebuild, and its reopening opens no archive",
              saved is True and INGESTS == [] and reopened == {} and ("S02", "swap_e") not in tab.marks,
              f"save() {saved}, queued {[argv[3] for argv in INGESTS]}, openings {reopened}, marks {tab.marks}")
        tab._refresh_archive_cells("S01")
        refreshed = opened.take()
        check("a refresh of S01's row, its file unchanged, opens no archive", refreshed == {},
              f"openings {refreshed}")
        # a rebuild: the row is read again from the new file, once
        write_archive(mth5 / "S01.h5", "S01", {"sr1000_0001": "swap_h: hx and hy exchanged at ingest; dc level "
                                                              "(median counts, rail %): hx +5.000e+07 0.10 ok"})
        opened.take()
        end_rebuild(app, state, "S01")
        rebuilt = opened.take()
        text = find(tab.table, "S01", "dc level").text()
        check("after a rebuild of S01 its row shows the new file (dc level and swap_h mark), read once",
              rebuilt.get("S01") == 1 and text == "hx ok 5.00e7" and ("S01", "swap_h") in tab.marks,
              f"openings {rebuilt}, dc level {text!r}, marks {sorted(tab.marks)}")
        # a file that does not open is tried again at every fill, once each time
        (mth5 / "S02.h5").unlink()
        (mth5 / "S02.h5").write_bytes(b"")
        opened.take()
        tab.reload()
        broken = opened.take()
        tab.reload()
        again = opened.take()
        check("an archive that does not open is marked, and read again, once, at each fill",
              broken.get("S02") == 1 and again.get("S02") == 1 and ("S02", "archive") in tab.marks,
              f"openings at the first fill {broken}, at the next {again}, marks {sorted(tab.marks)}")
        cell = find(tab.table, "S02", "dc level")
        check("the dc level cell of an archive that does not open reads - and says in its tooltip it is unreadable",
              cell.text() == "-" and cell.toolTip().startswith("archive unreadable: "),
              f"text {cell.text()!r}, tooltip {cell.toolTip()!r}")
        # a Save that unticks S02's swap_e while its archive does not open: what the file records is not known
        find(tab.table, "S02", "swap_e").setCheckState(Qt.Unchecked)
        saved = tab.save()
        pump(app, 0.3)
        queued = [argv[3] for argv in INGESTS]
        check("a Save that unticks a swap of S02, whose archive does not open, builds S02 again",
              saved is True and queued == ["S02"], f"save() {saved}, queued {queued}, boxes {BOXES}")
        end_rebuild(app, state, "S02")
        INGESTS.clear()
        # a read while a window read holds the file: neither kept nor marked, and read once at the lock's release
        write_archive(mth5 / "S02.h5", "S02", KEPT_COMMENTS["S02"])
        import h5py
        lock, reader = state.archive_lock, object()
        held = h5py.File(mth5 / "S02.h5", "r")
        lock.acquire(reader)
        try:
            tab._refresh_archive_cells("S02")
            during = ("S02", "archive") in tab.marks
        finally:
            held.close()
            lock.release(reader)
        opened.take()
        pump(app, 0.3)
        released = opened.take()
        check("S02 read while a window read held it is not marked, and is read once when the lock is released",
              not during and released.get("S02") == 1 and ("S02", "archive") not in tab.marks
              and find(tab.table, "S02", "dc level").text() == KEPT_CELLS["S02"][0],
              f"marked during {during}, openings at release {released}, marks {sorted(tab.marks)}")


def test_mark_selected(app, window, check) -> None:
    """A marked cell keeps its colour, box and text while its row is selected; an unmarked one takes the selection."""
    from PySide6.QtGui import QPalette
    path = archived_survey()
    mth5 = path.parent / "work" / "mth5"
    for site, comments in KEPT_COMMENTS.items():
        write_archive(mth5 / f"{site}.h5", site, comments)
    window.resize(1400, 900)
    window.show()
    window.open_survey(path)
    window.tabs.setCurrentWidget(window.metadata_tab)
    pump(app, 0.5)
    tab = window.metadata_tab
    table = tab.table
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "S02")
    table.scrollTo(table.model().index(row, COLUMNS.index("swap_e")))

    def drawn(site: str, column: str) -> tuple[str, str, set]:
        """Return a cell as drawn: the colour right of its tick box, inside its tick box, and every colour in it."""
        at = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == site)
        table.scrollTo(table.model().index(at, COLUMNS.index(column)))
        pump(app, 0.2)
        image = table.viewport().grab().toImage()
        rect = table.visualRect(table.model().index(at, COLUMNS.index(column)))
        middle = rect.center().y()
        every = {image.pixelColor(x, y).name() for x in range(rect.left(), rect.right() + 1)
                 for y in range(rect.top(), rect.bottom() + 1)}
        return (image.pixelColor(rect.right() - 6, middle).name(), image.pixelColor(rect.left() + 10, middle).name(),
                every)

    def colours() -> tuple[str, str, str]:
        """Return Ex and Ey right of its box, Hx and Hy right of its box, and Ex and Ey inside its box."""
        swap_e, swap_h = drawn("S02", "swap_e"), drawn("S02", "swap_h")
        return swap_e[0], swap_h[0], swap_e[1]

    table.clearSelection()
    plain = colours()
    window.state.set_site("S02")
    table.setFocus()
    selected = colours()
    archive = drawn("S02", "archive")[2]  # the unmarked archive cell of the selected row, its text "yes"
    tab.path_edit.setFocus()
    unfocused = colours()
    palette = table.palette()
    highlight = {palette.color(group, QPalette.Highlight).name() for group in (QPalette.Active, QPalette.Inactive)}
    text, highlighted = palette.color(QPalette.Text).name(), palette.color(QPalette.HighlightedText).name()
    # a click on the marked box ticks it off, as on any box
    rect = table.visualRect(table.model().index(row, COLUMNS.index("swap_e")))
    QTest.mouseClick(table.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(rect.left() + 10, rect.center().y()))
    pump(app, 0.2)
    clicked = find(table, "S02", "swap_e").checkState()
    check("S02's marked Ex and Ey box is in the notice colour with its row not selected, selected, and selected "
          "with the focus elsewhere, its tick box drawn on it, while its unmarked Hx and Hy box takes the selection "
          "colour",
          ("S02", "swap_e") in tab.marks and plain[0] == selected[0] == unfocused[0] == NOTICE_COLOUR
          and NOTICE_COLOUR not in (plain[2], selected[2], unfocused[2])
          and selected[1] in highlight and unfocused[1] in highlight and plain[1] not in highlight
          and clicked == Qt.Checked,
          f"(Ex and Ey, Hx and Hy, inside the Ex and Ey box) not selected {plain}, selected {selected}, without "
          f"focus {unfocused}, selection colours {sorted(highlight)}, the box after a click {clicked}")
    check("the unmarked archive cell of the selected S02 row has its text in the selection text colour",
          highlighted in archive and text not in archive,
          f"the text colour {text} in the cell {text in archive}, the selection text colour {highlighted} in it "
          f"{highlighted in archive}")
    # the archive cell of a file that does not open, marked: yellow with readable text, selected or not
    (mth5 / "S01.h5").unlink()
    (mth5 / "S01.h5").write_bytes(b"")
    tab.reload()
    table.clearSelection()
    tab.path_edit.setFocus()
    before = drawn("S01", "archive")
    window.state.set_site("S01")
    table.setFocus()
    during = drawn("S01", "archive")
    check("S01's archive cell, its file not opening, is in the notice colour with readable text with its row "
          "not selected and selected",
          ("S01", "archive") in tab.marks and before[0] == during[0] == NOTICE_COLOUR and text in during[2]
          and not highlight & during[2],
          f"not selected {before[0]}, selected {during[0]}, the text colour {text} in the selected cell "
          f"{text in during[2]}, selection colours in it {sorted(highlight & during[2])}, marks {sorted(tab.marks)}")


def main() -> int:
    print(__doc__.split("This test fails if:")[1].split("Mutations that")[0].strip())
    print()
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    failed, n_checks = [], 0

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal n_checks
        n_checks += 1
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    path = make_survey()
    previous = path.with_name("survey.yaml.previous")
    window.open_survey(path)
    pump(app)
    tab = window.metadata_tab
    table = tab.table

    def cell(site: str, column: str):
        row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == site)
        return table.item(row, COLUMNS.index(column))

    def row_cells(site: str) -> list:
        return [cell(site, column) for column in COLUMNS]

    # the row of a folder with no entry is read-only and greyed
    s03 = row_cells("S03")
    editable = [c.text() for c in s03 if c.flags() & Qt.ItemIsEditable]
    check("S03 has no editable cell", not editable, f"editable cells {editable}")
    colours = {c.foreground().color().name() for c in s03}
    check("S03 is greyed", colours == {DISABLED}, f"colours {colours}")
    tips = {c.toolTip() for c in s03}
    check("S03 cells carry the no entry tooltip", tips == {NO_ENTRY_TIP}, f"tooltips {tips}")
    for site in ("S01", "S02"):
        flags = cell(site, "dipole_length_ex").flags()
        check(f"{site} keeps its editable dipole cell", bool(flags & Qt.ItemIsEditable), f"flags {flags}")

    # Save of one cell: one line changes, the comments stay, the earlier file is kept
    before = path.read_bytes()
    cell("S02", "dipole_length_ex").setText("45")
    saved = tab.save()
    pump(app)
    after = path.read_bytes()
    diff = changes(before, after)
    check("Save of one cell returns True", saved is True, f"save() gave {saved}, boxes {BOXES}")
    check("Save changes that key's line only",
          diff == [(["    dipole_length_ex: 48.0\n"], ["    dipole_length_ex: 45.0\n"])], f"changes {diff}")
    check("Save keeps every comment", comment_texts(after.decode("utf-8")) == comment_texts(before.decode("utf-8")),
          f"comments {comment_texts(after.decode('utf-8'))}")
    n_cr = after.count(b"\r")
    check("Save keeps LF line endings", n_cr == 0, f"{n_cr} carriage returns")
    check("survey.yaml.previous holds the file before the Save",
          previous.is_file() and previous.read_bytes() == before,
          f"exists {previous.is_file()}, same bytes {previous.is_file() and previous.read_bytes() == before}")
    value = Survey.from_yaml(path).site("S02").dipole_length_ex
    check("Survey.site reads the new value", value == 45.0, f"S02 dipole_length_ex {value}")
    status, tip = tab.status_label.text(), tab.status_label.toolTip()
    check("the status line says Saved 1 change at 1 site. and its tooltip names the earlier copy",
          status == "Saved 1 change at 1 site." and "survey.yaml.previous" in tip, f"{status!r}, tooltip {tip!r}")

    # a unit typed in a number cell is not saved, and the status line says to type the number alone
    before = path.read_bytes()
    cell("S02", "dipole_length_ex").setText("47 m")
    saved = tab.save()
    pump(app)
    status = tab.status_label.text()
    check("a number cell holding a unit is not saved and the status line says what to type",
          saved is False and path.read_bytes() == before and "type the number alone, with no unit" in status,
          f"save() {saved}, status {status!r}")
    cell("S02", "dipole_length_ex").setText("45")

    # a cell typed equal to the default removes the site's own key
    before = path.read_bytes()
    cell("S02", "dipole_length_ex").setText("50")
    saved = tab.save()
    pump(app)
    after = path.read_bytes()
    diff = changes(before, after)
    check("a value equal to the default removes the key's line only",
          saved is True and diff == [(["    dipole_length_ex: 45.0\n"], [])], f"save() {saved}, changes {diff}")
    value = Survey.from_yaml(path).site("S02").dipole_length_ex
    check("S02 then reads the default", value == 50.0, f"S02 dipole_length_ex {value}")
    tip = tab.status_label.toolTip()
    check("the status line's tooltip says the key was removed and what the site now reads",
          "S02: dipole_length_ex removed (takes 50.0 from defaults:)" in tip, repr(tip))

    # an emptied cell removes the site's own key, and the status line says what the site now reads
    cell("S02", "dipole_length_ex").setText("44")
    tab.save()
    pump(app)
    cell("S02", "dipole_length_ex").setText("")
    saved = tab.save()
    pump(app)
    tip = tab.status_label.toolTip()
    value = Survey.from_yaml(path).site("S02").dipole_length_ex
    check("an emptied cell removes the key and the status line's tooltip says the site takes 50.0",
          saved is True and value == 50.0 and "S02: dipole_length_ex removed (takes 50.0 from defaults:)" in tip,
          f"save() {saved}, S02 dipole_length_ex {value}, tooltip {tip!r}")

    # Import site table through merge_table_row
    csv_path = SCRATCH / "flow" / "table.csv"
    csv_path.write_text(IMPORT_CSV, encoding="utf-8")
    s03_before = [c.text() for c in row_cells("S03")]
    counts = tab.import_site_table(csv_path)
    status = tab.status_label.text()
    check("Import counts two of four rows matched", counts == (2, 4), f"returned {counts}")
    check("Import counts one as in the file and one changed",
          status.startswith("2 of 4 sites matched: 1 as in the file, 1 changed"), repr(status))
    check("Import keeps the latitude S01 shows", cell("S01", "latitude").text() == "-31.5",
          f"S01 latitude cell {cell('S01', 'latitude').text()!r}")
    check("Import names the latitude disagreement", "S01 latitude -31.7 in the table, -31.5 kept" in status,
          repr(status))
    check("Import fills the elevation S01 lacks", cell("S01", "elevation").text() == "251",
          f"S01 elevation cell {cell('S01', 'elevation').text()!r}")
    check("Import sets S01's dipole_length_ey", cell("S01", "dipole_length_ey").text() == "47",
          f"S01 dipole_length_ey cell {cell('S01', 'dipole_length_ey').text()!r}")
    s03_after = [c.text() for c in row_cells("S03")]
    check("Import leaves the S03 row alone", s03_after == s03_before,
          f"changed {[(COLUMNS[i], a, b) for i, (a, b) in enumerate(zip(s03_before, s03_after)) if a != b]}")
    check("Import names S03 as a site with no entry",
          "not a site with an entry: S03 (press Add sites first)" in status and "not in this survey: S99" in status,
          repr(status))

    before = path.read_bytes()
    saved = tab.save()
    pump(app)
    after = path.read_bytes()
    diff = changes(before, after)
    want = [([], ["    elevation: 251.0\n", "    dipole_length_ey: 47.0\n"])]
    check("Save after Import adds the two values to S01 alone", saved is True and diff == want,
          f"save() {saved}, changes {diff}")
    sites = Survey.from_yaml(path).site_names()
    check("S03 still has no entry", "S03" not in sites, f"entries {sites}")
    check("the comments are as they were", comment_texts(after.decode("utf-8")) == comment_texts(SURVEY_TEXT),
          f"comments {comment_texts(after.decode('utf-8'))}")
    check("no box was shown", BOXES == [], f"boxes {BOXES}")

    # the New survey form refuses a name a new survey cannot take, and stays open
    try:
        check_survey_name("n" * 31)
        refusal = None
    except ValueError as exc:
        refusal = str(exc)
    dialog = metadata_edit.NewSurveyDialog(SCRATCH / "flow" / "surveys", window)
    dialog.folder_edit.setText(str(SCRATCH / "flow" / "raw"))
    dialog.name_edit.setText("n" * 31)
    dialog._accept()
    check("the New survey form with a 31-character name stays open and shows the library's message",
          dialog.result() != QDialog.Accepted and refusal is not None and "31 characters: 30 at most" in refusal
          and BOXES == [("warning", "New survey", refusal)], f"result {dialog.result()}, boxes {BOXES}")
    dialog.name_edit.setText("n" * 30)
    dialog._accept()
    check("the New survey form with a 30-character name is accepted with no further box",
          dialog.result() == QDialog.Accepted and len(BOXES) == 1, f"result {dialog.result()}, boxes {BOXES}")
    BOXES.clear()

    # New survey... on a survey.yaml that exists starts no job
    values = dialog.values()
    before, n_jobs = path.read_bytes(), len(window.state.runner.jobs)
    started = metadata_edit.start_new_survey(tab, window.state, values, path)
    pump(app)
    check("New survey... on a survey.yaml that exists starts no job and says to open it and press Add sites",
          started is False and len(window.state.runner.jobs) == n_jobs and path.read_bytes() == before
          and BOXES == [("information", "New survey", f"{path} exists: open it and press Add sites")],
          f"started {started}, jobs {len(window.state.runner.jobs) - n_jobs}, boxes {BOXES}")
    argv = metadata_edit.new_survey_argv(window.state, values, SCRATCH / "flow" / "surveys" / "n" / "survey.yaml")
    check("the command line built for a new survey has no --force",
          "--force" not in argv and Path(argv[1]).name == "new_survey.py" and "--name" in argv, str(argv))
    BOXES.clear()

    # the yellow line and the question before Save are for files another script writes again whole
    for label, generated_by, warned in (
            ("scripts/new_survey.py", "scripts/new_survey.py", False),
            ("another script", "scripts/burra_notes_to_yaml.py", True),
            ("a text that only mentions new_survey.py", "the field sheet script, not new_survey.py", True)):
        path = make_survey()
        text = path.read_bytes().decode("utf-8")
        path.write_bytes(text.replace("defaults:\n", f"generated_by: {generated_by}\ndefaults:\n", 1).encode("utf-8"))
        window.open_survey(path)
        pump(app)
        shown = not tab.warning_label.isHidden()
        before = path.read_bytes()
        cell("S02", "dipole_length_ex").setText("46")
        saved = tab.save()
        pump(app)
        asked = [box for box in BOXES if box[:2] == ("question", "Save survey.yaml")]
        check(f"generated_by {label}: the yellow line {'shown' if warned else 'hidden'}, Save "
              f"{'asks first' if warned else 'asks nothing'}",
              shown is warned and (len(asked) == 1) is warned and saved is (not warned)
              and (path.read_bytes() == before) is warned,
              f"line shown {shown} ({tab.warning_label.text()!r}), questions {len(asked)}, saved {saved}")
        BOXES.clear()

    for part in (test_form, test_add_sites, test_check, test_save_held, test_swaps, test_gain, test_swap_rows,
                 test_rebuild, test_apply_chain, test_apply_report, test_apply_lock, test_apply_burst,
                 test_apply_broken, test_apply_waiting, test_apply_cancel,
                 test_apply_refused, test_apply_real, test_apply_drops,
                 test_apply_order, test_site_column, test_kept_records, test_mark_selected):
        print(f"{part.__name__}:")
        BOXES.clear()
        ANSWERS.clear()
        INGESTS.clear()
        reset_rebuilds(window.metadata_tab)
        try:
            part(app, window, check)
        except Exception as exc:  # a crash of the code is a failure of the criterion under test
            check(f"{part.__name__} ran", False, f"{type(exc).__name__}: {exc}")

    window.close()
    print()
    if failed:
        print(f"FAIL  gui_new_survey_flow_unit ({len(failed)} of {n_checks} checks failed): {', '.join(failed)}")
        return 1
    print(f"PASS  gui_new_survey_flow_unit (0 of {n_checks} checks failed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
