# -*- coding: utf-8 -*-
"""
Unit test for the filters of a burst site: its own filters.yaml entry alone, never its recorded site's

A scratch Phoenix survey at 150 Hz declares E7 and RR (synthetic
recordings, `phoenix_files_unit.write_recording`) and their burst sites
E7H and RRH (24 kHz), whose raw archives are empty MTH5 files in the
workspace. The recorded sites declare a 50 Hz notch, first in filters.yaml
(case "filters.yaml"), then in their survey.yaml entries (case "entry").
Last, filters.yaml also holds a high-pass under E7H's own name (case
"own"). In each case the test reads `Survey.site`, the Build MTH5 plan
(scripts/ingest_site.py's `plan_site`), `mt_workbench.ingest.processing_archive`
with `build_variant` replaced by a recorder that refuses, scripts/process_rr.py's
`resolve` and `print_resolution` (with `check_pair` replaced: no archive is
read) and the Process tab's Run options line (`RunOptions.describe_filters`,
the call the tab makes when the pair changes), with "use declared filters"
on.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/burst_filters_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - (A, cases filters.yaml and entry) E7H's `SiteConfig.filters` is not
    empty; the Build MTH5 plan of E7H has a variant step or a variant cell
    other than "none"; `processing_archive(E7H)` calls `build_variant` or
    returns another file than E7H.h5; `resolve` of E7H / RRH does not give
    E7H a status with no variant and "none declared", does not read RRH as
    it is (virtual, RRH.h5), or its printed resolution does not name
    E7H.h5 as the raw archive read for the local; the filter records of
    E7H and RRH are not []; or the Run options line of E7H / RRH names a
    filter kind for either burst site or does not say it is read from the
    raw archive;
  - (B, case own) E7H's filters are not its own high-pass, E7 does not keep
    its notch, the plan of E7H does not build ``E7H_f<hash of the
    high-pass>.h5``, `resolve` of E7H / RRH does not name that variant "to
    build", `resolve` of RRH / E7H takes E7H as a virtual remote instead
    of naming its variant, or the Run options line of E7H does not name hp;
  - (C, the control, every case) E7's filters are not the notch, its
    variant is not ``E7_f<hash of the notch>.h5``, its plan does not build
    that variant, `resolve` of E7 / RR does not name it "to build" or
    takes RR as virtual, or the Run options line of E7 / RR does not name
    the notch for both;
  - (D) a `filters:` key in E7H's own survey.yaml entry is not refused, or
    the refusal does not say that E7H takes none of E7's filters and that
    its own go in filters.yaml under E7H.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import h5py  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts"), str(REPO / "tests")]

import mt_workbench.ingest as ingest  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.stack_builder import RunOptions  # noqa: E402
from mt_workbench.survey import Survey  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import phoenix_files_unit  # noqa: E402

SCRATCH = scratch_dir("burst_filters_unit")
NOTCH = [{"notch": {"f0": 50, "harmonics": 1, "q": 30, "passes": 2}}]
HP = [{"hp": {"cutoff_hz": 0.001, "order": 4}}]
BURSTS = ("E7H", "RRH")


def write_survey(case: str) -> Path:
    """Write the scratch survey of one case and return its survey.yaml."""
    root = SCRATCH / case.replace(".", "_")
    shutil.rmtree(root, ignore_errors=True)
    for site, key in (("E7", "MTU5"), ("RR", "MTU8")):
        receiver, model, mapping = phoenix_files_unit.RECEIVERS[key]
        phoenix_files_unit.write_recording(root / "raw" / site, receiver, model, mapping)
    (root / "work" / "mth5").mkdir(parents=True)
    for site in BURSTS:  # an MTH5 0.2 layout with the station and no run
        with h5py.File(root / "work" / "mth5" / f"{site}.h5", "w") as f:
            f.create_group(f"Experiment/Surveys/burst_filters/Stations/{site}")
    span = {"start": "2020-11-05T22:45:00Z", "end": "2020-11-06T01:00:00Z"}
    sites = {"E7": {**span, "remote": "RR"}, "RR": dict(span),
             "E7H": {"bursts_of": "E7", "sample_rate": 24000.0, "remote": "RRH"},
             "RRH": {"bursts_of": "RR", "sample_rate": 24000.0}}
    if case == "entry":
        sites["E7"]["filters"] = NOTCH
        sites["RR"]["filters"] = NOTCH
    else:
        declared = {"E7": NOTCH, "RR": NOTCH, **({"E7H": HP} if case == "own" else {})}
        (root / "filters.yaml").write_text(yaml.safe_dump(declared, sort_keys=False), encoding="utf-8")
    config = {"name": "burst_filters", "instrument": "phoenix", "sample_rate": 150,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "defaults": {"dipole_length_ex": 0.0, "dipole_length_ey": 0.0, "calibration_dir": "sensors",
                           "channels": ["ex", "ey", "hx", "hy"]},
              "processing": {"min_period": 4 ** (22 / 6) / 6000, "max_period": 5000.0, "periods_per_decade": 10.0},
              "sites": sites}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def plan(ingest_cli, survey: Survey, survey_yaml: Path, site: str):
    """Return the Build MTH5 plan of one site (`plan_site`, as the batch and the window's job make it)."""
    args = ingest_cli.build_parser().parse_args([str(survey_yaml), site])
    return ingest_cli.plan_site(survey, site, survey.site_dirs(), args)


def resolved(rr, survey_yaml: Path, local: str, remote: str) -> tuple[dict, str]:
    """Return process_rr's resolution of a pair, filters on, and its printed form."""
    args = rr.build_parser().parse_args([str(survey_yaml), local, remote, "--dry-run"])
    res = rr.resolve(args, dt.datetime(2026, 12, 7, 7, 0, tzinfo=dt.timezone.utc))
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        rr.print_resolution(res)
    return res, printed.getvalue()


def line_parts(options: RunOptions, station: str, remote: str) -> list[str]:
    """Return the Run options filter line of a pair, split into the station's and the remote's parts."""
    options.describe_filters(station, remote)
    return options.filters_label.text().replace(" (edit on the Filter Data tab)", "").split(" | ")


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    import ingest_site as ingest_cli
    import process_rr as rr

    rr.check_pair = lambda *args, **kwargs: {}
    built = []

    def refuse_build(survey, site_name, *args, **kwargs):
        built.append(site_name)
        raise RuntimeError(f"build_variant called for {site_name}")

    ingest.build_variant = refuse_build
    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
    state = State()
    options = RunOptions(state)
    for case in ("filters.yaml", "entry", "own"):
        survey_yaml = write_survey(case)
        survey = Survey.from_yaml(survey_yaml)
        state.open_survey(survey_yaml, fetch_basemap=False)
        options.reload()
        mth5 = survey.workspace / "mth5"
        tag = f"[{case}]"

        # (C) the control: the recorded site and its declaration as before
        e7 = survey.site("E7")
        want_e7 = f"E7_f{ingest.filters_hash(NOTCH)}.h5"
        job = plan(ingest_cli, survey, survey_yaml, "E7")
        res, _ = resolved(rr, survey_yaml, "E7", "RR")
        status = res["local_status"] or {}
        check(f"{tag} (C) E7 keeps its notch, variant name and plan",
              e7.filters == NOTCH and ingest.variant_path(survey, "E7").name == want_e7 and job.variant_step
              and job.variant == f"{want_e7} built",
              f"filters {e7.filters}, variant {ingest.variant_path(survey, 'E7').name}, plan {job.variant!r}")
        check(f"{tag} (C) process_rr E7 / RR: E7's variant to build, RR not virtual",
              status.get("variant") is not None and Path(status["variant"]).name == want_e7
              and str(status.get("variant_state")).startswith("to build") and res["virtual_remote"] is False,
              f"status {status.get('variant')} {status.get('variant_state')!r}, virtual {res['virtual_remote']}")
        parts = line_parts(options, "E7", "RR")
        check(f"{tag} (C) Run options line of E7 / RR names the notch for both",
              len(parts) == 2 and all("notch" in p for p in parts), f"{parts}")

        if case == "own":
            # (B) a filters.yaml entry under the burst site's own name applies to it
            e7h = survey.site("E7H")
            want = f"E7H_f{ingest.filters_hash(HP)}.h5"
            job = plan(ingest_cli, survey, survey_yaml, "E7H")
            check(f"{tag} (B) E7H has its own high-pass, E7 its notch", e7h.filters == HP and e7.filters == NOTCH,
                  f"E7H {e7h.filters}, E7 {e7.filters}")
            check(f"{tag} (B) the Build MTH5 plan of E7H builds {want}",
                  job.variant_step and job.variant == f"{want} built", f"{job.variant!r}, step {job.variant_step}")
            res, _ = resolved(rr, survey_yaml, "E7H", "RRH")
            status = res["local_status"] or {}
            check(f"{tag} (B) process_rr E7H / RRH: E7H's own variant to build",
                  status.get("variant") is not None and Path(status["variant"]).name == want
                  and str(status.get("variant_state")).startswith("to build"),
                  f"status {status.get('variant')} {status.get('variant_state')!r}")
            res, _ = resolved(rr, survey_yaml, "RRH", "E7H")
            status = res["remote_status"] or {}
            check(f"{tag} (B) process_rr RRH / E7H: E7H not virtual, its own variant named",
                  res["virtual_remote"] is False and status.get("variant") is not None
                  and Path(status["variant"]).name == want,
                  f"virtual {res['virtual_remote']}, status {status.get('variant')} {status.get('variant_state')!r}")
            parts = line_parts(options, "E7H", "RRH")
            check(f"{tag} (B) Run options line of E7H names hp and not the notch",
                  "hp" in parts[0] and "notch" not in parts[0], f"{parts}")
            continue

        # (A) the recorded sites' notch does not reach their burst sites
        e7h = survey.site("E7H")
        check(f"{tag} (A) E7H has no filters", not e7h.filters, f"{e7h.filters}")
        job = plan(ingest_cli, survey, survey_yaml, "E7H")
        check(f"{tag} (A) the Build MTH5 plan of E7H builds no variant", not job.variant_step and job.variant == "none",
              f"{job.variant!r}, step {job.variant_step}")
        try:
            path = ingest.processing_archive(survey, "E7H", use_filters=True)
        except Exception as exc:  # the defect: a variant build started
            path = f"{type(exc).__name__}: {exc}"
        check(f"{tag} (A) processing_archive(E7H) is E7H.h5 and builds nothing",
              isinstance(path, Path) and path == mth5 / "E7H.h5" and "E7H" not in built, f"{path}, built {built}")
        res, printed = resolved(rr, survey_yaml, "E7H", "RRH")
        status = res["local_status"]
        check(f"{tag} (A) process_rr E7H / RRH: E7H status raw, no variant, none declared",
              status is not None and status.get("variant") is None and status.get("variant_state") == "none declared"
              and Path(status["raw"]).name == "E7H.h5", f"{status}")
        reads = [line for line in printed.splitlines() if line.startswith(("local_reads:", "remote_reads:"))]
        check(f"{tag} (A) process_rr E7H / RRH: reads E7H.h5 raw and RRH.h5 as it is, filters on",
              res["ignore_filters"] is False and res["virtual_remote"] is True
              and Path(res["remote_archive"]).name == "RRH.h5"
              and len(reads) == 2 and reads[0].endswith("E7H.h5 (raw archive, filters: none declared)")
              and reads[1].endswith("RRH.h5 (as it is)"), f"{reads}")
        records = {s: rr._declared_filters(res["survey"], s, res["raw_sites"]) for s in BURSTS}
        check(f"{tag} (A) the filter records of E7H and RRH are []", records == {"E7H": [], "RRH": []}, f"{records}")
        parts = line_parts(options, "E7H", "RRH")
        check(f"{tag} (A) Run options line of E7H / RRH names no filter and says raw archive",
              len(parts) == 2 and all("notch" not in p and "declares: none" in p and "raw archive" in p
                                      for p in parts), f"{parts}")

    # (D) a filters: key in a burst site's own entry is refused, and the refusal names where its filters go
    survey_yaml = write_survey("filters.yaml")
    config = yaml.safe_load(survey_yaml.read_text(encoding="utf-8"))
    config["sites"]["E7H"]["filters"] = HP
    survey_yaml.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    try:
        Survey.from_yaml(survey_yaml).site("E7H")
        said = "no refusal"
    except ValueError as exc:
        said = str(exc)
    check("(D) filters: in E7H's own entry is refused, pointing at filters.yaml under E7H",
          "filters on a burst site" in said and "filters.yaml under E7H" in said and "none of E7's" in said, said)
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  burst_filters_unit: {len(failed)} check(s)" if failed else "PASS  burst_filters_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
