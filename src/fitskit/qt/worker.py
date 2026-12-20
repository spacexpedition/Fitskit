"""Run long steps (master frames, calibration) off the GUI thread so the window never freezes."""

from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot


class Worker(QObject):
    """Runs fn(progress) in a thread. Emits progress(done, total, message), then done(result) or failed(text)."""

    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            result = self.fn(lambda d, t, m: self.progress.emit(int(d), int(t), str(m)))
        except (ValueError, FileNotFoundError) as e:  # expected problems: show the plain message
            self.failed.emit(str(e))
        except Exception as e:  # anything else: show the type too, for bug reports
            traceback.print_exc()
            self.failed.emit(f"{type(e).__name__}: {e}")
        else:
            self.done.emit(result)


class _Relay(QObject):
    """Lives on the GUI thread, so the worker's signals reach it queued and the callbacks run there.
    (A plain function or lambda connected to a worker signal would run on the worker thread, and
    touching widgets from there crashes the app on Windows.)"""

    def __init__(self, parent, on_progress, on_done, on_failed, on_finished=None):
        super().__init__(parent)
        self._cb = (on_progress, on_done, on_failed, on_finished)

    @Slot(int, int, str)
    def progress(self, d, t, m):
        self._cb[0](d, t, m)

    @Slot(object)
    def done(self, r):
        self._cb[1](r)

    @Slot(str)
    def failed(self, m):
        self._cb[2](m)

    @Slot()
    def finished(self):
        if self._cb[3] is not None:
            self._cb[3]()
        self.deleteLater()


def start(parent, fn, on_progress, on_done, on_failed, on_finished=None) -> QThread:
    """Start fn in a new thread; all callbacks (including on_finished) run on the GUI thread.
    Returns the thread (keep a reference)."""
    thread = QThread(parent)
    worker = Worker(fn)
    worker.moveToThread(thread)
    relay = _Relay(parent, on_progress, on_done, on_failed, on_finished)
    thread.started.connect(worker.run)
    worker.progress.connect(relay.progress, Qt.QueuedConnection)
    worker.done.connect(relay.done, Qt.QueuedConnection)
    worker.failed.connect(relay.failed, Qt.QueuedConnection)
    # quit() is thread-safe; call it directly from the worker thread so the GUI thread never has to
    worker.done.connect(thread.quit, Qt.DirectConnection)
    worker.failed.connect(thread.quit, Qt.DirectConnection)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(relay.finished, Qt.QueuedConnection)
    thread._worker = worker  # keep the worker alive as long as the thread
    thread._relay = relay
    thread.start()
    return thread
