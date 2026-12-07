# -*- coding: utf-8 -*-
"""
Threaded archive reads and the archive lock

A whole-record read of a broadband site, and a full-rate detail read, take
long enough to stall the window, so reads run off the GUI thread. A
`ReadThread` runs one `mt_workbench.gui.archive` function and returns its result
with the `tag` it was started with, so the tab can tell which request has
returned.

`ArchiveLock` keeps one archive open at a time across threads. Every
reader `acquire`s it before opening an archive and `release`s it once the
file is closed; a reader that could not acquire it retries on `changed`. It
is a flag rather than a mutex: it is used on the GUI thread only, and
workers signal back to the GUI thread to release it.

Readers are of two kinds. A foreground reader reads what the user waits for
at that moment: the segment store's worker, the Time Series tree's window
reads, the Filter Data window chooser and preview, a Cross-powers compute
or window read, the Stacks tab's member check, the Process tab's command
line of a tensor run. A background reader fills a view the user is not
waiting on: the availability chart's batches, the Process tab's recipe
picker's run reads (`stack_builder.RunsReader`) and the window bars' span
reads. A foreground reader that finds the lock held calls `wait_for`: the
lock notes it, and when a background reader holds the lock it emits
`give_up`, on which the chart's batch stops at its next archive. The
Process tab's command line takes the lock once for a press of its button;
a press while the lock is held waits as the others do and is finished
when the lock is free. A background reader asks
with ``background=True`` and is refused while a foreground reader waits or
holds a claim (`hold_back`). On a release the foreground readers retry
first; a waiter that does not take the lock then no longer waits, and the
background readers are called again. The Metadata tab's rebuild after a
Save is not a taker of the lock: while it waits for a free lock it asks
the holder to give the lock up (`wait_for`) and holds the background
readers back (`hold_back`) until its job has started.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal


class ReadThread(QThread):
    """Run `fn(*args)` off the GUI thread and emit the result with `tag`.

    Args:
        fn: The read function.
        tag: Any value identifying the request; emitted with the result.
        *args: Arguments of `fn`.
        report_progress (bool): Pass `progress=self.progress.emit` to `fn`.
        parent (QObject | None): Qt parent.
    """

    progress = Signal(int, str)  # (percent, message), if `report_progress`
    result = Signal(object, object)  # (tag, what the read returned)
    failed = Signal(object, str)  # (tag, message)

    def __init__(self, fn, tag, *args, report_progress: bool = False, parent=None):
        super().__init__(parent)
        self.fn, self.tag, self.args = fn, tag, args
        self.report_progress = report_progress

    def run(self) -> None:
        """Call the read function and emit `result` or `failed`."""
        kwargs = {"progress": self.progress.emit} if self.report_progress else {}
        try:
            out = self.fn(*self.args, **kwargs)
        except Exception as exc:  # the archive may be missing, busy or short
            self.failed.emit(self.tag, f"{type(exc).__name__}: {exc}")
        else:
            self.result.emit(self.tag, out)


class ArchiveLock(QObject):
    """Records which object may have an archive open: one holder, or none.

    Foreground readers go first (see the module docstring): a background
    reader is refused while a foreground reader waits for the lock or holds
    a claim, and is asked to give the lock up when a foreground reader
    starts to wait.
    """

    changed = Signal()  # after every acquire and release
    give_up = Signal()  # a foreground reader waits while a background reader holds the lock

    def __init__(self, parent=None):
        super().__init__(parent)
        self.holder = None
        self.background = False  # the holder is a background reader
        self._waiting: list = []  # foreground readers refused since the last release
        self._claims: list = []  # foreground readers holding back the background ones without a file open

    @property
    def busy(self) -> bool:
        """True while someone holds the lock."""
        return self.holder is not None

    @property
    def foreground_waiting(self) -> bool:
        """True while a foreground reader waits for the lock or holds a claim."""
        return bool(self._waiting or self._claims)

    def can_take(self, holder, background: bool = False) -> bool:
        """Return True when `holder` may take the lock now; nothing changes.

        Args:
            holder: The reader asking.
            background (bool): True for a background reader, which may not
                take a free lock while a foreground reader waits or holds a
                claim.

        Returns:
            bool: True if `holder` holds the lock or may take it.
        """
        if self.holder is holder:
            return True
        if self.holder is not None:
            return False
        return not (background and self.foreground_waiting)

    def wait_for(self, holder) -> None:
        """Record the foreground reader `holder` as waiting for the lock; ask a background holder to give it up.

        Called by a foreground reader that found the lock held. The note
        lasts until the next release.
        """
        if self.holder is holder:
            return
        if holder not in self._waiting:
            self._waiting.append(holder)
        if self.holder is not None and self.background:
            self.give_up.emit()

    def hold_back(self, holder) -> None:
        """Keep the background readers off the lock, without a file open, until `let_go(holder)`.

        A foreground reader whose files are closed but whose result is
        still being worked out (the segment worker's QC) claims the time it
        needs: other foreground readers may still take the lock.
        """
        if holder not in self._claims:
            self._claims.append(holder)

    def let_go(self, holder) -> None:
        """End the claim of `hold_back`; the background readers are called when the lock is free."""
        if holder in self._claims:
            self._claims.remove(holder)
            if self.holder is None and not self.foreground_waiting:
                self.changed.emit()

    def acquire(self, holder, background: bool = False) -> bool:
        """Take the lock for `holder`.

        Args:
            holder: The object taking the lock.
            background (bool): True for a background reader (`can_take`).

        Returns:
            bool: True if `holder` now holds the lock (including when it
            already did); False if another object holds it, or `holder` is a
            background reader and a foreground reader waits.
        """
        if not self.can_take(holder, background):
            return False
        if self.holder is None:
            self.holder = holder
            self.background = bool(background)
            if holder in self._waiting:
                self._waiting.remove(holder)
            self.changed.emit()
        return True

    def release(self, holder) -> None:
        """Release the lock if `holder` holds it.

        `changed` is emitted, and the waiting foreground readers retry in
        its slots. When none of them took the lock, they no longer wait
        and `changed` is emitted again for the background readers.
        """
        if self.holder is not holder:
            return
        self.holder = None
        self.background = False
        self.changed.emit()
        if self.holder is None and self._waiting:
            self._waiting.clear()
            if not self._claims:
                self.changed.emit()
