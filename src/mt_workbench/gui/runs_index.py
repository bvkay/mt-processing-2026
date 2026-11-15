# -*- coding: utf-8 -*-
"""
The runs the Stacks tab's chart read, kept beside the archives, `<workspace>/mth5/runs_index.json`

The availability chart reads every archive's run lists and dc verdicts
(`mt_workbench.gui.availability_model.read_runs`) into
`availability_model.RunsCache`, which lives in memory, so without this file
every launch reads every archive again. The file keeps one record per
archive read, with the stamp the read was made at (path, modification time
in ns and size, as `RunsCache.stamp` gives them)::

    {"format": "mt_workbench runs index", "version": "3f2a...",
     "records": [{"survey": "my_survey", "site": "S01", "path": ".../mth5/S01.h5",
                  "mtime_ns": 1758695400000000000, "size": 1333842,
                  "all": [start_0, end_0, start_1, end_1], "H": "all", "E": [], "dc": {"hx": "ok"}}]}

The run lists are flat lists of ns, start then end of each run; "H" or
"E" reads "all" when it holds the same runs as "all". A record answers only
while the archive's three stamp values are as they were. `version` is a
digest of the source of the functions that make a record (`code_version`),
so a file written by other reading code is not used: a change of those
functions, of the roles or of the dc rule changes it without anyone
remembering to. The digest does not cover the code that chooses which
record answers (`RunsCache.stamp`, `RunsCache.kept` and `load`), nor the
libraries a record depends on (the time parse of pandas, the reads of
h5py). The file is JSON, which runs no code when it is read.

`load` reads the file when a survey opens; a missing, damaged, cut,
foreign or other-version file answers no record, and the next `save`
replaces it. `save` writes the records of the archives in that folder,
whole, to a temporary name moved onto the final name (`_save`, the one
function that writes the file); a folder that cannot be written to is left
as it was, with a line in the log. Two windows saving at once each write
their own records: the records one of them drops are read again from the
archives at the next opening.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import functools
import hashlib
import inspect
import json
from pathlib import Path

from loguru import logger

from mt_workbench.masks import replace_text

INDEX_FILE = "runs_index.json"
FORMAT = "mt_workbench runs index"
FIELDS = ("all", "H", "E")
SAME = "all"  # "H" or "E" holding the runs of "all"


def index_path(archive_dir) -> Path:
    """Return `<archive_dir>/runs_index.json`."""
    return Path(archive_dir) / INDEX_FILE


@functools.lru_cache(maxsize=1)
def code_version() -> str:
    """Return a digest of the code a record depends on: the readers, the roles and the dc rule.

    The source of each function (and the value of each constant) below
    goes into the digest, with this module's own layout functions, so a
    file written by another state of any of them is not used. Without
    the source (a frozen build), every launch reads again.

    Returns:
        str: The hex digest, or "" when the source cannot be read.
    """
    from mt_workbench import crosspower, dclevel, intersite
    from mt_workbench.gui import availability_model as am

    parts = [am.read_runs, am.summary_runs, intersite.archive_runs, intersite._ns, crosspower._roles,
             dclevel.recorded_levels, dclevel.run_comments, dclevel.station_group, dclevel._text,
             dclevel.levels_in, dclevel.parse_level_note, dclevel.channel_summary, encode, decode]
    constants = [am.FIELD_ROLES, am.SUMMARY_TABLE, am.SUMMARY_FIELDS, sorted(am.AUX_GROUPS),
                 dclevel.VERDICT_ORDER, dclevel.RUN_RE.pattern, dclevel.NOTE_PREFIX, dclevel.NOTE_PREFIX_V,
                 dclevel.NOTE_ITEM.pattern, FORMAT, FIELDS, SAME]
    digest = hashlib.sha256()
    try:
        for fn in parts:
            digest.update(inspect.getsource(fn).encode("utf-8"))
    except (OSError, TypeError):
        return ""
    digest.update(repr(constants).encode("utf-8"))
    return digest.hexdigest()


def encode(key: tuple[str, str], stamp: tuple, runs: dict) -> dict:
    """Return one record of the file: a (survey, site) key, its archive's stamp and its `read_runs` answer."""
    record = {"survey": key[0], "site": key[1], "path": stamp[0], "mtime_ns": stamp[1], "size": stamp[2]}
    every = runs["all"]
    for field in FIELDS:
        spans = runs[field]
        record[field] = SAME if field != "all" and spans == every else [t for span in spans for t in span]
    record["dc"] = dict(runs["dc"])
    return record


def decode(record: dict) -> tuple[tuple[str, str], tuple, dict]:
    """Return (key, stamp, runs) of one record, as `RunsCache` keeps them.

    Raises:
        ValueError: If the record is not of the layout `encode` writes.
    """
    if not isinstance(record, dict):
        raise ValueError("a record is not a mapping")
    key = (record["survey"], record["site"])
    stamp = (record["path"], record["mtime_ns"], record["size"])
    if not all(isinstance(v, str) for v in (*key, stamp[0])) or not all(
            type(v) is int for v in stamp[1:]):
        raise ValueError("a record's names or stamp are of another type")
    runs: dict = {}
    for field in FIELDS:
        flat = record[field]
        if field != "all" and flat == SAME:
            runs[field] = list(runs["all"])
            continue
        if not isinstance(flat, list) or len(flat) % 2 or not all(type(t) is int for t in flat):
            raise ValueError(f"a record's {field} runs are not pairs of ns")
        runs[field] = list(zip(flat[0::2], flat[1::2]))
    dc = record["dc"]
    if not isinstance(dc, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in dc.items()):
        raise ValueError("a record's dc verdicts are not channel names and verdicts")
    runs["dc"] = dict(dc)
    return key, stamp, runs


def load(archive_dir) -> dict[tuple[str, str], tuple[tuple, dict]]:
    """Return the records of `<archive_dir>/runs_index.json` as `RunsCache` keeps them.

    Args:
        archive_dir: The workspace's mth5 folder.

    Returns:
        dict: (survey, site) to (stamp, runs); {} when the file is missing,
        does not parse, is of another layout or another version, or when
        any record in it is damaged (any error while the file is read or a
        record is decoded, with a line in the log).
    """
    version = code_version()
    if not version:
        return {}
    try:
        with open(index_path(archive_dir), encoding="utf-8") as handle:
            doc = json.load(handle)
        if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("version") != version:
            return {}
        records = doc["records"]
        if not isinstance(records, list):
            return {}
        out = {}
        for record in records:
            key, stamp, runs = decode(record)
            out[key] = (stamp, runs)
        return out
    except FileNotFoundError:
        return {}
    except Exception as exc:  # noqa: BLE001 (a file that cannot be used starts empty, whatever it holds)
        logger.info(f"{index_path(archive_dir)} not used: {type(exc).__name__}: {exc}")
        return {}


def text_of(records: dict[tuple[str, str], tuple[tuple, dict]]) -> str:
    """Return the file's text for these records, sorted by survey and site."""
    doc = {"format": FORMAT, "version": code_version(),
           "records": [encode(key, stamp, runs) for key, (stamp, runs) in sorted(records.items())]}
    return json.dumps(doc, separators=(",", ":")) + "\n"


def _save(path: Path, text: str) -> None:
    """Write the file atomically; a folder that cannot be written to is left as it was, with a log line."""
    try:
        replace_text(path, text)
    except OSError as exc:
        logger.warning(f"{path} not written: {exc}")


def save(archive_dir, records: dict[tuple[str, str], tuple[tuple, dict]]) -> None:
    """Write the records of the archives in `archive_dir` to its runs_index.json, whole.

    Does nothing without the code's version (a frozen build).

    Args:
        archive_dir: The workspace's mth5 folder.
        records (dict): (survey, site) to (stamp, runs), of archives in that folder.
    """
    if not code_version():
        return
    _save(index_path(archive_dir), text_of(records))
