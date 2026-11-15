# -*- coding: utf-8 -*-
"""
The index of a workspace's tensor products, `<workspace>/tf/tensor_index.json`

The View tensors tab lists the telluric and magnetic tensors that
`scripts/process_intersite.py` writes, each with a JSON sidecar of about
50 kB. A burst survey holds thousands of them (Kalkaroo: 9,017 sidecars,
439 MB), and reading every sidecar to list them takes seconds when the
files are in the system's cache and minutes when they are not. The index
keeps, per product stem, the facts the tab shows (the tab's `run_facts`)
with the sidecar's modification time and size they were read at::

    {"version": "3f0c...", "products": {"L_te-B_rr-R": {"mtime_ns": 1763000000000000000, "size": 48211,
                                                       "facts": {"kind": "telluric", ...}}}}

An entry is used only while its sidecar's time and size are as recorded,
so a new or rewritten sidecar is read again. ``facts`` is null for a
sidecar that reads and is not a tensor's. A sidecar that cannot be read
has no entry and is read again at every listing, as the tab reports it.

``version`` names the code that made the facts (a digest the tab takes
from its reading function): an index of another version is not used. A
missing, damaged, cut or foreign file gives no entry and is replaced at
the next save, and so does a file that reads as JSON and still cannot be
used (a stamp too large for an integer, a nesting too deep to parse). An
entry whose facts lack a key the tab reads is left out, so its sidecar is
read again. The facts go through JSON, so a tuple comes back as a list;
the tab's readers take both.

`_save` is the one function that writes the file, atomically
(`mt_workbench.masks.replace_text`); a folder that cannot be written is
left as it was, with a log line. On Windows the move onto the final name
is refused while another process has the file open (a second window
listing the same folder): the save is then given up with a log line, the
file stays whole, and the next launch reads the sidecars of the entries
that save would have added.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import json
from pathlib import Path

from loguru import logger

from mt_workbench.masks import replace_text

INDEX_FILE = "tensor_index.json"


def index_path(tf_dir) -> Path:
    """Return `<tf_dir>/tensor_index.json`."""
    return Path(tf_dir) / INDEX_FILE


def load(tf_dir, version: str, keys=()) -> dict[str, tuple[tuple[int, int], dict | None]]:
    """Return the index's entries as ``{stem: ((st_mtime_ns, st_size), facts)}``.

    Args:
        tf_dir (str or Path): The products folder.
        version (str): The version the entries must carry.
        keys (iterable of str): The keys facts must hold to be used.

    Returns:
        dict: The entries, {} when the file is missing, does not read as
        an index, carries another version or holds a value that cannot be
        taken (any error while it is read or its entries are taken). An
        entry that is not of the index's form, or whose facts lack one of
        `keys`, is left out.
    """
    try:
        return _entries(tf_dir, version, frozenset(keys))
    except FileNotFoundError:
        return {}
    except Exception as exc:  # noqa: BLE001 (a file that cannot be used starts empty, whatever it holds)
        logger.info(f"{index_path(tf_dir)} not used: {type(exc).__name__}: {exc}")
        return {}


def _entries(tf_dir, version: str, keys: frozenset) -> dict[str, tuple[tuple[int, int], dict | None]]:
    """Read the index file and take its entries, for `load`, which catches what this raises."""
    with open(index_path(tf_dir), encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict) or document.get("version") != version:
        return {}
    products = document.get("products")
    if not isinstance(products, dict):
        return {}
    out = {}
    for stem, entry in products.items():
        try:
            stamp = (int(entry["mtime_ns"]), int(entry["size"]))
            facts = entry["facts"]
        except (KeyError, TypeError, ValueError):
            continue
        if facts is None or (isinstance(facts, dict) and keys <= facts.keys()):
            out[str(stem)] = (stamp, facts)
    return out


def _save(tf_dir, version: str, entries: dict[str, tuple[tuple[int, int], dict | None]]) -> None:
    """Write the index file atomically from ``{stem: ((st_mtime_ns, st_size), facts)}``.

    A folder that cannot be written, or facts that do not go into JSON,
    leave the file as it was, with a log line.
    """
    products = {stem: {"mtime_ns": stamp[0], "size": stamp[1], "facts": facts}
                for stem, (stamp, facts) in sorted(entries.items())}
    try:
        text = json.dumps({"version": version, "products": products}, separators=(",", ":")) + "\n"
        replace_text(index_path(tf_dir), text)
    except (OSError, TypeError, ValueError) as exc:
        logger.warning(f"{index_path(tf_dir)} not written: {exc}")
