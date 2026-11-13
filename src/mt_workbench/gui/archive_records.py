# -*- coding: utf-8 -*-
"""
What the Metadata table shows of each archive, read once and kept per state of the file

The Metadata tab shows two things an archive records in its run comments:
the raw DC level the ingest measured (the dc level cell) and the exchanges
it applied (the marks of the swap boxes). `read_record` opens the archive
once (`mt_workbench.dclevel.run_comments`) and gives both as an
`ArchiveRecord`: the dc level cell as text, sort key, text colour and
tooltip (`dc_level_cell`), and the two swap records
(`mt_workbench.ingest.swaps_in`). A record holds the built cell and the
two flags in place of the rows of every run: a burst archive holds
thousands of runs, and the cell needs only its text and its tooltip.

`ArchiveRecords`, held by the window's `State`, keeps each record under the
archive's path with its modification time and size
(`mt_workbench.gui.availability_model.RunsCache.stamp`), so a fill of the
table, the reopening of a Save and a refresh of one row take a kept record
after a stat, with no file opened, as long as the file is as it was read.
An archive built again, replaced or deleted is read again, and a read that
fails is tried again at the next call.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mt_workbench.dclevel import OK, OPEN, VERDICT_ORDER, channel_summary, counts_text, levels_in, run_comments
from mt_workbench.gui.availability_model import RunsCache
from mt_workbench.gui.theme import BAD_COLOUR, NOTICE_COLOUR
from mt_workbench.ingest import swaps_in

NO_RECORD = len(VERDICT_ORDER)  # the dc level cell's sort key without a record: after ok
NO_RECORD_TIP = ("no dc level recorded: the archive was built before the ingest recorded it; "
                 "scripts/dc_level_check.py reads its samples, and a rebuild records it")


@dataclass(frozen=True, slots=True)
class ArchiveRecord:
    """What the Metadata table shows of one archive.

    Attributes:
        dc_text (str): The dc level cell's text, "-" without a record.
        dc_key (int): Its sort key, the most severe verdict's `VERDICT_ORDER`
            value, NO_RECORD without a record.
        dc_colour (str | None): Its text colour, BAD_COLOUR with an open
            input, NOTICE_COLOUR with a saturated channel, else None.
        dc_tip (str): Its tooltip: every run and channel, or NO_RECORD_TIP.
        swap_e (bool): Whether a run comment records the exchange of ex and ey.
        swap_h (bool): Whether a run comment records the exchange of hx and hy.
    """

    dc_text: str
    dc_key: int
    dc_colour: str | None
    dc_tip: str
    swap_e: bool
    swap_h: bool

    @property
    def swaps(self) -> dict[str, bool]:
        """dict[str, bool]: ``{"swap_e": ..., "swap_h": ...}``, as `mt_workbench.ingest.recorded_swaps` gives it."""
        return {"swap_e": self.swap_e, "swap_h": self.swap_h}


def dc_level_cell(levels: dict[str, list[dict]]) -> tuple[str, int, str | None, str]:
    """Return the dc level cell of a site's recorded levels.

    Args:
        levels (dict[str, list[dict]]): `mt_workbench.dclevel.recorded_levels`
            of the site.

    Returns:
        tuple: (text, sort key, text colour, tooltip). The text is
        "<channel> <verdict> <median>" per channel
        (`mt_workbench.dclevel.channel_summary`), followed by "in k of n
        runs" when only some of the channel's runs have a verdict other
        than ok; the sort key puts open input? first, then saturated?, ok
        and no record; the colour is red with an open input and yellow
        with a saturated channel; the tooltip lists every run and channel.
        Without a record: ("-", NO_RECORD, None, NO_RECORD_TIP).
    """
    if not levels:
        return "-", NO_RECORD, None, NO_RECORD_TIP
    parts = []
    for channel in channel_summary(levels):
        runs = (f" in {channel['n_verdict']} of {channel['n_runs']} runs"
                if channel["verdict"] != OK and channel["n_verdict"] < channel["n_runs"] else "")
        parts.append(f"{channel['channel']} {channel['verdict']} {counts_text(channel['median_counts'])}{runs}")
    worst = min(VERDICT_ORDER[row["verdict"]] for rows in levels.values() for row in rows)
    colour = None
    if worst < VERDICT_ORDER[OK]:
        colour = BAD_COLOUR if worst == VERDICT_ORDER[OPEN] else NOTICE_COLOUR
    lines = [f"{run} {row['channel']}: median {counts_text(row['median_counts'])} counts, "
             f"rail {100 * row['rail_fraction']:.2f} %, {row['verdict']}"
             for run, rows in levels.items() for row in rows]
    return ", ".join(parts), worst, colour, "\n".join(["raw DC level recorded at ingest, per run and channel:", *lines])


def read_record(path: Path, survey_name: str, site: str) -> ArchiveRecord:
    """Read what the Metadata table shows of a site's archive, in one opening of the file.

    Args:
        path (Path): The archive.
        survey_name (str): The survey's name.
        site (str): Station id.

    Returns:
        ArchiveRecord: The dc level cell and the two swap records.

    Raises:
        OSError: If the archive does not open.
        KeyError: If no survey group of the archive holds the station.
    """
    comments = run_comments(path, survey_name, site)
    swaps = swaps_in(comments.values())
    text, key, colour, tip = dc_level_cell(levels_in(comments, site))
    return ArchiveRecord(text, key, colour, tip, swaps["swap_e"], swaps["swap_h"])


class ArchiveRecords:
    """The `ArchiveRecord` of each archive read, kept under its path, modification time and size.

    Attributes:
        opened (int): The archives read so far (`read_record` calls), kept
            or not.
    """

    def __init__(self):
        self._kept: dict[tuple[str, str], tuple[tuple, ArchiveRecord]] = {}  # (survey, site) -> (stamp, record)
        self.opened = 0

    def get(self, path, survey_name: str, site: str) -> ArchiveRecord:
        """Return the record of a site's archive as the file is now, read only when none is kept for it.

        Args:
            path: The site's archive.
            survey_name (str): The survey's name.
            site (str): Station id.

        Returns:
            ArchiveRecord: The kept record when the file's path, modification
            time and size are those it was read at, else the record read now.

        Raises:
            OSError: If the archive does not open; the failed read is not
                kept.
            KeyError: If no survey group of the archive holds the station;
                the failed read is not kept.
        """
        key = (survey_name, site)
        stamp = RunsCache.stamp(path)
        kept = self._kept.get(key)
        if stamp is not None and kept is not None and kept[0] == stamp:
            return kept[1]
        self._kept.pop(key, None)
        self.opened += 1
        record = read_record(path, survey_name, site)
        if stamp is not None and RunsCache.stamp(path) == stamp:  # the file did not change while it was read
            self._kept[key] = (stamp, record)
        return record

    def __len__(self) -> int:
        """Return the number of records kept."""
        return len(self._kept)
