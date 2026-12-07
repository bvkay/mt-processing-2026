# -*- coding: utf-8 -*-
"""
Scratch and fork-clone locations for the tests

Portable scratch directories and fork-clone locations shared by tests/*.py.
The tests import it flat (`from _scratch import scratch_dir, fork_clone`), in
the same way as `import instrument_samples`. The test scripts run directly
(`python tests/whatever_unit.py`), so `tests/` is on `sys.path` without extra
setup.

Environment variables:
    MT_WORKBENCH_TEST_SCRATCH: base of the scratch directories (default: the OS
        temp directory).
    MT_WORKBENCH_FORKS: parent of the forked-dependency clones. Unset, a
        fork's clone is the source tree the installed package was built from
        (`installed_source`, from its ``direct_url.json``), so each python
        environment's fork tests compare it with its own clones; failing
        that, DEFAULT_FORKS/<name>.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import json
import os
import tempfile
from importlib import metadata
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

# The parent of the sibling git clones (mth5, mt-metadata, aurora, mt-io,
# mt-timeseries) the *_fork_unit.py tests look for, when MT_WORKBENCH_FORKS is unset.
DEFAULT_FORKS = Path("D:/BEN")
# the distribution each fork's clone installs
DISTRIBUTIONS = {"mth5": "mth5", "mt-metadata": "mt_metadata", "mt-io": "mt_io", "mt-timeseries": "mt_timeseries",
                 "aurora": "aurora"}


def scratch_dir(name: str) -> Path:
    """Return a scratch directory for one test, creating it if needed.

    Args:
        name (str): Name of the test's directory.

    Returns:
        Path: <MT_WORKBENCH_TEST_SCRATCH or the OS temp directory>/mt_workbench_tests/<name>.
    """
    base = Path(os.environ.get("MT_WORKBENCH_TEST_SCRATCH", tempfile.gettempdir()))
    path = base / "mt_workbench_tests" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def forks_dir(name: str) -> Path:
    """Return the expected clone location of a forked dependency.

    The path is returned whether or not the clone exists. The fork tests use it
    to name the expected location in a SKIPPED message and check for the clone
    with `fork_clone`.

    Args:
        name (str): Directory name of the fork, e.g. "mth5".

    Returns:
        Path: <MT_WORKBENCH_FORKS or DEFAULT_FORKS>/<name>.
    """
    base = Path(os.environ.get("MT_WORKBENCH_FORKS", str(DEFAULT_FORKS)))
    return base / name


def installed_source(name: str) -> Path | None:
    """Return the git checkout the installed package of a fork was built from, if it was built from one.

    Read from the distribution's ``direct_url.json`` (written by pip for an
    install from a local folder).

    Args:
        name (str): Directory name of the fork, e.g. "mth5".

    Returns:
        Path | None: The folder, when it holds a `.git` entry; None for a
        package installed from an index or not installed.
    """
    try:
        text = metadata.distribution(DISTRIBUTIONS.get(name, name)).read_text("direct_url.json")
    except metadata.PackageNotFoundError:
        return None
    url = json.loads(text).get("url", "") if text else ""
    if not url.startswith("file:"):
        return None
    path = Path(url2pathname(urlparse(url).path))
    return path if (path / ".git").exists() else None


def fork_clone(name: str) -> Path | None:
    """Return the clone directory of a forked dependency, if present.

    With MT_WORKBENCH_FORKS unset, the source tree the installed package was
    built from (`installed_source`) comes first, so a second environment
    built from other branches is tested against its own clones.

    Args:
        name (str): Directory name of the fork, e.g. "mth5".

    Returns:
        Path | None: That source tree, else the `forks_dir` location when it
        holds a `.git` entry, otherwise None.
    """
    if "MT_WORKBENCH_FORKS" not in os.environ:
        source = installed_source(name)
        if source is not None:
            return source
    path = forks_dir(name)
    return path if (path / ".git").exists() else None
