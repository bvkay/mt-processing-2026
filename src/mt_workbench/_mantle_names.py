# -*- coding: utf-8 -*-
"""
The import names of the MANTLE package and whether one of them is installed

MANTLE is being renamed: `CANDIDATES` holds the planned import name first
and the provisional one second, and `mt_workbench._mantle` imports the
package by the first name that resolves. `installed` answers whether either
name is installed without importing it, so the window can draw its engine
choice on any machine and without loading MANTLE. The rename touches
`CANDIDATES` alone.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import importlib.util

CANDIDATES = ("mantle", "mt_proc")  # the planned import name first, the provisional one second


def installed() -> bool:
    """Return whether a MANTLE package is installed under one of `CANDIDATES`, without importing it.

    A name counts when the import system finds a module spec for it. The
    package is not imported, so a package that is found but fails on its
    import still counts here and fails when a run imports it.

    Returns:
        bool: True when a spec is found for one of the names.
    """
    for name in CANDIDATES:
        try:
            if importlib.util.find_spec(name) is not None:
                return True
        except (ImportError, ValueError):
            continue
    return False
