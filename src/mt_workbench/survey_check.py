# -*- coding: utf-8 -*-
"""
The check of a survey before ingest: what stops it and what is doubtful

`check_survey` goes through a loaded survey site by site and returns one
`Finding` for each gap: a level ("stop" when the ingest of that site fails
or gives wrong products, "warn" when the student should look), a name from
`LEVELS`, and a message that says what is wrong and what to do. It lists the
data folder once (`Survey.site_dirs`, which tells a site folder by its
files) and tests whether a site's archive ``<workspace>/mth5/<site>.h5``
exists. For each EDL site it reads the GPS-UTC leap seconds of the first
.gps day files (`_rollover_finding`). It opens no other file of the
data and writes no file.

A site is checked by its kind. A recorded site has every check. A derived
site (`derived_from:`) and an observatory are made from an archive and
have no row on a field sheet, so only their own entry, declination, notes
and `remote:` are checked. A burst site (`bursts_of:`) takes its recorded
site's settings (but its filters, which are its own filters.yaml entry
alone), so only its own entry and its `remote:` are checked. A
site folder with no entry is listed, and its name checked. A Phoenix site
whose folder holds burst files (`.td_24k`, found by name only) and that no
burst site names is noted, with the Add sites that declares it.

`usual_dipoles` counts the recorded sites that take the usual dipole
lengths and azimuths of `defaults:`, and `usual_dipoles_text` is the line
that says so, and `count_line` the last line, with what to do next.
scripts/check_survey.py prints the findings, and the Check button of the
GUI's Metadata tab lists them, both in the order of `ORDER`.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta, timezone
from itertools import islice
from pathlib import Path

from .survey import GPS_WEEK_ROLLOVER_S, OBSERVATORY, SiteConfig, Survey, _window_time, check_site_name
from .survey_file import DIPOLE_KEYS

STOP, WARN = "stop", "warn"
# every finding and its level; scripts/check_survey.py prints the stops first, each level in this order
LEVELS = {
    "data_root_missing": STOP,
    "site_refused": STOP,
    "site_name": STOP,
    "folder_without_entry": WARN,
    "entry_without_folder": WARN,
    "no_position": WARN,
    "no_declination": WARN,
    "span_suspect": WARN,
    "gps_week_rollover_unset": WARN,
    "gps_week_rollover_contradicted": WARN,
    "orangebox_full_scales": STOP,
    "phoenix_calibration": STOP,
    "burst_site_missing": WARN,
    "dipoles_not_set": WARN,
    "dipoles_not_perpendicular": WARN,
    "remote_unknown": WARN,
}
# the order the findings are listed in, by scripts/check_survey.py and the Check list of the GUI: the stops first
ORDER = sorted(LEVELS, key=lambda name: LEVELS[name] != STOP)
# GPS-UTC leap seconds in force from each UTC date (IERS Bulletin C, the leap seconds of 1999-01-01 to
# 2017-01-01); a date after the last entry takes its count, until IERS announces another
GPS_UTC_LEAP_SECONDS = (("1999-01-01", 13), ("2006-01-01", 14), ("2009-01-01", 15), ("2012-07-01", 16),
                        ("2015-07-01", 17), ("2017-01-01", 18))
# the TAIP time sentence of an EDL day file (.gps): >RTM, hhmmss and milliseconds, DDMMYYYY, then the
# receiver's GPS-UTC offset in seconds (`receiver_leap_seconds`)
RTM_SENTENCE = re.compile(r">RTM\d{9}(\d{2})(\d{2})(\d{4})(\d{2})")
# how many of a site's first .gps day files with a counted sentence `receiver_leap_seconds` reads
GPS_FILES_READ = 5
# a record longer than this is taken for a wrong clock or a wrong stamp, in days
SPAN_MAX_DAYS = 400.0
# how far from a right angle the two electric lines may be laid, in degrees
AZIMUTH_TOLERANCE = 20.0
# the sentence scripts/new_survey.py once wrote into the notes of every site it made
OLD_DIPOLE_NOTE = "dipole lengths and azimuths from defaults - set them from the field sheet"


@dataclass(frozen=True)
class Finding:
    """One gap the check found.

    Attributes:
        site (str | None): The site; None for the survey as a whole.
        name (str): A key of `LEVELS`.
        level (str): "stop" or "warn".
        message (str): What is wrong and what to do.
    """

    site: str | None
    name: str
    level: str
    message: str


def _entry(survey: Survey, name: str) -> dict:
    """Return a site's own entry; {} for a bare header and for an entry that is not a block of keys."""
    entry = (survey.config.get("sites") or {}).get(name)
    return entry if isinstance(entry, dict) else {}


def _recorded(entry: dict) -> bool:
    """True for an entry with raw files of its own: not derived, not a burst site, not an observatory."""
    return not (entry.get("derived_from") or entry.get("bursts_of") or entry.get("instrument") == OBSERVATORY)


def _survey_yaml(survey: Survey) -> str:
    """Return the survey.yaml path as a command takes it: forward slashes, quoted when it holds a blank."""
    text = (survey.config_dir / "survey.yaml").as_posix()
    return f'"{text}"' if " " in text else text


def _north(layout_north) -> str:
    """Return the north the azimuths are counted from, in words."""
    return "geographic north" if layout_north == "geographic" else "magnetic north"


def _number(value) -> str:
    """Return a number written short (50.0 as 50); any other value as it is."""
    return f"{value:g}" if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def _name_message(name: str) -> str | None:
    """Return why a site name is refused (`mt_workbench.survey.check_site_name`), None for a name every store takes."""
    try:
        check_site_name(name)
    except ValueError as exc:
        return str(exc)
    return None


def _span_message(survey: Survey, config: SiteConfig) -> str | None:
    """Return the message of a span that ends before it starts, is too long or does not read as two times."""
    if not config.start or not config.end:
        return None
    try:
        days = (_window_time(config.end) - _window_time(config.start)).total_seconds() / 86400.0
    except ValueError:
        length = "not two times"
    else:
        if 0.0 < days <= SPAN_MAX_DAYS:
            return None
        length = f"{days:.4g} days"
    return (f"span {config.start} to {config.end} ({length}) looks wrong: check the logger clock and the file "
            f"stamps, then python scripts/survey_set.py {_survey_yaml(survey)} {config.name} start=... end=...; "
            f"fix it before running declination.py, which takes the span's midpoint")


def leap_seconds_at(t: float) -> int | None:
    """Return the GPS-UTC leap seconds in force at a UTC instant (`GPS_UTC_LEAP_SECONDS`).

    Args:
        t (float): Unix seconds.

    Returns:
        int | None: The count; None before the table's first date.
    """
    day = datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%d")
    counts = [count for since, count in GPS_UTC_LEAP_SECONDS if since <= day]
    return counts[-1] if counts else None


def _gps_files(folder: Path):
    """Yield (stamp, path) of an EDL site folder's .gps day files, the first day first.

    A PR6-24 writes each day into a folder named by its day of the year
    (``043``), so the day folders are listed one at a time, in day order
    from the day after the largest gap between two of them counted round
    the year (a record across a new year starts in December), and a caller
    that stops early lists no more. A folder without day folders is
    searched whole. Within a day folder the files go by their stamps.

    Args:
        folder (Path): The site's data folder.

    Yields:
        tuple: (unix seconds of the name's stamp, path).
    """
    from .instruments import file_start

    def stamped(paths) -> list[tuple[int, Path]]:
        out = []
        for path in paths:
            try:
                out.append((file_start(path, "edl"), path))
            except (ValueError, AttributeError):
                continue
        return sorted(out)

    days = sorted((int(d.name), d) for d in folder.iterdir() if d.is_dir() and re.fullmatch(r"\d{3}", d.name))
    if not days:
        yield from stamped(folder.rglob("*.gps"))
        return
    gaps = [(days[(k + 1) % len(days)][0] - day) % 366 or 366 for k, (day, _d) in enumerate(days)]
    first = (gaps.index(max(gaps)) + 1) % len(days)
    for _day, path in days[first:] + days[:first]:
        yield from stamped(path.glob("*.gps"))


def receiver_leap_seconds(folder: Path, files: int = GPS_FILES_READ) -> tuple[int, Path] | None:
    """Return the GPS-UTC leap seconds an EDL site's receiver reports, and the first day file that reports it.

    The day files ``<prefix>YYMMDDhhmmss.gps`` of the site folder are read
    first day first (`_gps_files`) for the TAIP time sentences (``>RTM`` +
    hhmmss and milliseconds, DDMMYYYY, the receiver's GPS-UTC offset in two
    digits, then the fix; `RTM_SENTENCE`) until `files` of them have given
    one. A sentence counts when its offset is not 00 (what a receiver
    writes before it has the UTC parameters) and its date is the file's
    stamped date or the day after: a file stamped by a logger clock not
    yet set from the receiver (Grampians 2016: files named 2003-01-01
    whose sentences read 2016) says nothing of the stamps. The most common
    offset is the receiver's. At most 4 x `files` files are read.

    Args:
        folder (Path): The site's data folder.
        files (int): How many day files with a counted sentence to read.

    Returns:
        tuple | None: (count, the first file that reports it); None with no
        .gps file or no counted sentence.
    """
    found: list[tuple[int, Path]] = []
    used = 0
    for stamp, path in islice(_gps_files(Path(folder)), 4 * files):
        day = datetime.fromtimestamp(stamp, tz=timezone.utc).date()
        text = path.read_text(encoding="ascii", errors="replace")
        kept = []
        for m in RTM_SENTENCE.finditer(text):
            dd, mm, yyyy, offset = (int(g) for g in m.groups())
            try:
                said = date(yyyy, mm, dd)
            except ValueError:
                continue
            if offset != 0 and 0 <= (said - day).days <= 1:
                kept.append((offset, path))
        if kept:
            found += kept
            used += 1
            if used == files:
                break
    if not found:
        return None
    count = Counter(c for c, _p in found).most_common(1)[0][0]
    return count, next(p for c, p in found if c == count)


def _rollover_finding(survey: Survey, config: SiteConfig, folder: Path | None) -> tuple[str, str] | None:
    """Return (name, message) when an EDL site's GPS leap seconds and its `gps_week_rollover` disagree; else None.

    The receiver's GPS-UTC leap-second count (`receiver_leap_seconds`) is a
    clock of its own: a receiver that missed the GPS week rollover stamps
    its files 1024 weeks early but still knows the leap seconds of its real
    date (AusLAMP Queensland 2025-26: files named 2006-2007, 18 leap
    seconds). With the key 0, a count larger than the one in force at the
    file's stamped date ("gps_week_rollover_unset"); with the key 1, a
    count smaller than the one in force at the stamp plus 1024 weeks
    ("gps_week_rollover_contradicted"). A folder, file or sentence that
    cannot be read gives no finding (a missing folder has its own).

    Args:
        survey (Survey): The survey, for the command in the message.
        config (SiteConfig): The site's merged settings.
        folder (Path | None): The site's data folder.

    Returns:
        tuple[str, str] | None: The finding's name and message.
    """
    from .instruments import file_start

    if folder is None:
        return None
    try:
        got = receiver_leap_seconds(Path(folder))
        if got is None:
            return None
        count, path = got
        stamp = float(file_start(path, "edl"))
    except (OSError, ValueError, AttributeError):
        return None
    rolled = stamp + GPS_WEEK_ROLLOVER_S
    yaml_path, name = _survey_yaml(survey), config.name
    if not config.gps_week_rollover:
        due = leap_seconds_at(stamp)
        if due is None or count <= due:
            return None
        moved = _moved_span(config, GPS_WEEK_ROLLOVER_S)
        this = f" (this one: python scripts/survey_set.py {yaml_path} {name} {moved})" if moved else ""
        return ("gps_week_rollover_unset",
                f"its GPS receiver reports {count} leap seconds (GPS-UTC) in {path.name}, stamped {_day(stamp)}, "
                f"when {due} were in force (IERS Bulletin C): the receiver knows leap seconds that had not happened "
                f"yet, the mark of a missed GPS week rollover (the record then from {_day(rolled)}). Set the key: "
                f"python scripts/survey_set.py {yaml_path} defaults gps_week_rollover=1 --yes, move every site's "
                f"start and end by 1024 weeks to UTC{this}, and ingest again")
    due = leap_seconds_at(rolled)
    if due is None or count >= due:
        return None
    moved = _moved_span(config, -GPS_WEEK_ROLLOVER_S)
    return ("gps_week_rollover_contradicted",
            f"the key moves this record to {_day(rolled)}, when {due} leap seconds (GPS-UTC) were in force, and its "
            f"GPS receiver reports {count} in {path.name}, stamped {_day(stamp)}: the receiver's own count says "
            f"the stamps are right. If so: python scripts/survey_set.py {yaml_path} {name} gps_week_rollover=0"
            f"{f' {moved}' if moved else ''}, and ingest again")


def _day(seconds: float) -> str:
    """Return a unix time as its UTC date."""
    return datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%d")


def _moved_span(config: SiteConfig, seconds: int) -> str:
    """Return "start=... end=..." with a site's start and end moved by `seconds`; "" when either does not read."""
    try:
        start, end = _window_time(config.start), _window_time(config.end)
    except ValueError:
        return ""
    if start is None or end is None:
        return ""
    step = timedelta(seconds=seconds)
    return " ".join(f"{key}={(t + step).isoformat().replace('+00:00', 'Z')}"
                    for key, t in (("start", start), ("end", end)))


def _phoenix_message(survey: Survey, config: SiteConfig) -> str | None:
    """Return the message of a Phoenix site without a receiver calibration, as ingest would look for it.

    A relative `calibration_dir` is looked for in the survey folder, then
    under `data_root`, as `mt_workbench.ingest._calibration_dir` does.
    """
    serial = config.serial or "<serial>"
    files = f"the receiver's {serial}_*.rxcal.json and the coils' <serial>_*.scal.json files"
    if not config.calibration_dir:
        return (f"calibration_dir is not set: copy {files} into a folder sensors beside survey.yaml, then "
                f"python scripts/survey_set.py {_survey_yaml(survey)} defaults calibration_dir=sensors --yes")
    folder = Path(config.calibration_dir)
    if not folder.is_absolute():
        folder = next((c for c in (survey.config_dir / folder, survey.data_root / folder) if c.is_dir()),
                      survey.config_dir / folder)
    if folder.is_dir() and any(folder.glob(f"{config.serial or '*'}_*.rxcal.json")):
        return None
    return f"no receiver calibration for {serial} in {folder}: copy {files} there"


def _azimuth_message(config: SiteConfig) -> str | None:
    """Return the message of two electric lines that are not laid about 90 degrees apart."""
    try:
        apart = (float(config.azimuth_ey) - float(config.azimuth_ex)) % 180.0
    except (TypeError, ValueError):
        apart = None
    if apart is not None and abs(apart - 90.0) <= AZIMUTH_TOLERANCE:
        return None
    return (f"Ex azimuth {_number(config.azimuth_ex)} and Ey azimuth {_number(config.azimuth_ey)} (deg from "
            f"{_north(config.layout_north)}) are not about 90 deg apart: check the field sheet (a serial typed "
            f"in the azimuth column, or the same direction twice)")


def _stack_names(survey: Survey) -> set[str]:
    """Return the names of the recipes in the survey's stacks.yaml; empty when it cannot be read."""
    # imported here: mt_workbench.stacks loads mth5, which no other part of the check needs
    from .stacks import StacksError, load_recipes

    try:
        valid, errors = load_recipes(survey)
    except (StacksError, OSError):
        return set()
    return set(valid) | set(errors)


def _settings_findings(survey: Survey, config: SiteConfig, recorded: bool, instrument: str) -> list[tuple]:
    """Return (name, message) for each gap in the merged settings of a site that is not a burst site."""
    out = []
    yaml_path = _survey_yaml(survey)
    placed = config.latitude is not None and config.longitude is not None
    if recorded and not placed:
        out.append(("no_position", "has no position: set latitude and longitude from the field sheet "
                                   "(declination, the map and remote distances need it)"))
    if placed and config.start and config.declination is None:
        out.append(("no_declination",
                    f"has no declination: run python scripts/declination.py {yaml_path} {config.name} --write "
                    f"(command line; leave the site out to fill every site, which also recomputes those already "
                    f"set); the value is recorded with the products and is never applied to the data"))
    if recorded and (message := _span_message(survey, config)):
        out.append(("span_suspect", message))
    if recorded and instrument == "orangebox" and None in (config.electric_full_scale_uv,
                                                           config.magnetic_full_scale_nt):
        out.append(("orangebox_full_scales",
                    f"Orange Box full scales not set: uncomment electric_full_scale_uv and magnetic_full_scale_nt "
                    f"in defaults: of survey.yaml and set them from the field notes (25000 uV for the +/-2.5 V "
                    f"boxes before July 2010, 100000 for the +/-10 V ones; 70000 or 100000 nT), or python "
                    f"scripts/survey_set.py {yaml_path} defaults electric_full_scale_uv=25000 "
                    f"magnetic_full_scale_nt=70000 --yes"))
    if recorded and instrument == "phoenix" and (message := _phoenix_message(survey, config)):
        out.append(("phoenix_calibration", message))
    if OLD_DIPOLE_NOTE in str(config.notes or ""):
        out.append(("dipoles_not_set", "notes say the dipoles were never set from the field sheet: set them, or "
                                       "confirm the usual values and remove that sentence"))
    if recorded and (message := _azimuth_message(config)):
        out.append(("dipoles_not_perpendicular", message))
    return out


def check_survey(survey: Survey, raw_sites: dict[str, Path] | None = None) -> list[Finding]:
    """List what stops an ingest of the survey's sites and what is doubtful.

    The survey-wide finding comes first, then the sites of `sites:` in file
    order, then the site folders with no entry. With `data_root` not found
    the two folder findings are left out, since no folder can be listed.

    Args:
        survey (Survey): The survey, as loaded from its survey.yaml.
        raw_sites (dict[str, Path] | None): Site name to data folder, when
            the caller holds the map of `Survey.site_dirs` already; None
            lists the data folder here.

    Returns:
        list[Finding]: One per gap; empty when the check found none.
    """
    found: list[Finding] = []

    def add(site, name, message):
        found.append(Finding(site, name, LEVELS[name], message))

    have_root = survey.data_root.is_dir()
    if not have_root:
        add(None, "data_root_missing", f"data folder {survey.data_root} not found: connect the drive, or correct "
                                       f"data_root in survey.yaml")
    folders = (survey.site_dirs() if raw_sites is None else raw_sites) if have_root else {}
    names = survey.site_names()
    stacks = None
    for name in names:
        own = (survey.config.get("sites") or {}).get(name)
        if not isinstance(name, str):
            add(str(name), "site_name", f"site {name} is written as a number in survey.yaml ({name}:): put it in "
                                        f"quotes by hand ('{name}':)")
            continue
        if own is not None and not isinstance(own, dict):
            add(name, "site_refused", f"the entry of {name} in survey.yaml is the value {own!r}, not a block of "
                                      f"key: value lines: check the indentation of the lines around it")
            continue
        entry = _entry(survey, name)
        recorded = _recorded(entry)
        try:
            config, instrument = survey.site(name), survey.instrument_of(name)
        except ValueError as exc:
            add(name, "site_refused", str(exc))
            config = None
        except (TypeError, AttributeError) as exc:
            add(name, "site_refused", f"{name}: a value in its entry has the wrong kind ({exc}): compare each "
                                      f"key of the entry with another site's")
            config = None
        if recorded and (message := _name_message(name)):
            add(name, "site_name", message)
        archive = survey.workspace / "mth5" / f"{name}.h5"
        if recorded and have_root and name not in folders and not archive.exists():
            add(name, "entry_without_folder", "has an entry but no data folder under data_root and no archive: "
                                              "check the folder name")
        if config is None:
            continue
        if not entry.get("bursts_of"):
            for finding, message in _settings_findings(survey, config, recorded, instrument):
                add(name, finding, message)
        if recorded and instrument == "edl" and (rolled := _rollover_finding(survey, config, folders.get(name))):
            add(name, *rolled)
        remote = config.remote
        if remote and remote not in names and remote not in folders:
            stacks = _stack_names(survey) if stacks is None else stacks
            if remote not in stacks:
                add(name, "remote_unknown", f"remote {remote} is not a site of this survey: the Process tab will "
                                            f"ignore it; correct the name, or remove it with python "
                                            f"scripts/survey_set.py {_survey_yaml(survey)} {name} remote=")
    if folders:
        recorded = {name: folders[name] for name in names if isinstance(name, str) and name in folders}
        try:
            bursts, _notes = survey.missing_burst_sites(recorded, read_rate=False)
        except (OSError, ValueError):
            bursts = {}
        for burst, entry in bursts.items():
            site = entry["bursts_of"]
            add(site, "burst_site_missing", f"its folder holds Phoenix burst files (.td_24k) and no burst site names "
                                            f"it: press Add sites, which declares {burst} (bursts_of: {site})")
    for name in sorted(set(folders) - {str(n) for n in names}):
        if message := _name_message(name):
            add(name, "site_name", message)
        add(name, "folder_without_entry", "has a data folder but no entry: press Add sites (or run new_survey.py "
                                          "again)")
    return found


def usual_dipoles(survey: Survey) -> tuple[int, int]:
    """Count the recorded sites that take the usual dipoles and those with a dipole key of their own.

    A site has a dipole key of its own when its entry holds any of
    `mt_workbench.survey_file.DIPOLE_KEYS`. Derived sites, burst sites and
    observatories are not counted: no field sheet has a row for them.

    Args:
        survey (Survey): The survey.

    Returns:
        tuple[int, int]: (sites with no dipole key of their own, sites with one).
    """
    own = [any(key in _entry(survey, name) for key in DIPOLE_KEYS)
           for name in survey.site_names() if _recorded(_entry(survey, name))]
    return own.count(False), own.count(True)


def count_line(findings: list[Finding], n_sites: int) -> str:
    """Return the line that counts the findings of each level and says what to do next.

    Args:
        findings (list[Finding]): The findings of `check_survey`.
        n_sites (int): The sites checked: the entries and the folders with no entry.

    Returns:
        str: ``S STOP and W WARN, naming N of M site(s): <what to do>``.
    """
    stops = sum(f.level == STOP for f in findings)
    warns = len(findings) - stops
    named = len({f.site for f in findings if f.site is not None})
    what = ("fix every STOP before ingest, then run this check again" if stops else
            "no STOP, so ingest can run; look at each WARN first" if warns else "ready for ingest")
    return f"{stops} STOP and {warns} WARN, naming {named} of {n_sites} site(s): {what}"


def usual_dipoles_text(survey: Survey) -> str:
    """Return the line that says how many sites take the usual dipoles, and what the file cannot tell.

    The usual values are those of `defaults:`, or the built-in ones of
    `SiteConfig` for a key `defaults:` does not hold.

    Args:
        survey (Survey): The survey.

    Returns:
        str: The line scripts/check_survey.py prints below the findings.
    """
    built_in = {f.name: f.default for f in fields(SiteConfig)}
    usual = {key: survey.defaults.get(key, built_in[key]) for key in (*DIPOLE_KEYS, "layout_north")}
    without, with_own = usual_dipoles(survey)
    return (f"dipoles and azimuths: {without} site(s) have no dipole key of their own and take "
            f"{_number(usual['dipole_length_ex'])}/{_number(usual['dipole_length_ey'])} m, "
            f"{_number(usual['azimuth_ex'])}/{_number(usual['azimuth_ey'])} deg from "
            f"{_north(usual['layout_north'])}; {with_own} have their own. A site entered as usual looks the same "
            f"as one never entered: compare the first number with the field sheets.")
