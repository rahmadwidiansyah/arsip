"""Utilitas menjalankan pekerjaan lambat (DB/jaringan) di luar thread UI."""

from __future__ import annotations

from typing import Any, Callable, Optional, Set

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class TaskSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


class FunctionTask(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn
        self.signals = TaskSignals()

    @Slot()
    def run(self) -> None:  # pragma: no cover - dijalankan di thread pool
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(str(exc))
        else:
            self.signals.succeeded.emit(result)
        finally:
            self.signals.finished.emit()


def submit_task(
    fn: Callable[[], Any],
    *,
    on_success: Optional[Callable[[Any], None]] = None,
    on_error: Optional[Callable[[str], None]] = None,
    on_finished: Optional[Callable[[], None]] = None,
    keep_alive: Optional[Set[FunctionTask]] = None,
) -> FunctionTask:
    task = FunctionTask(fn)
    if on_success is not None:
        task.signals.succeeded.connect(on_success)
    if on_error is not None:
        task.signals.failed.connect(on_error)
    if on_finished is not None:
        task.signals.finished.connect(on_finished)
    if keep_alive is not None:
        keep_alive.add(task)
        task.signals.finished.connect(lambda: keep_alive.discard(task))
    QThreadPool.globalInstance().start(task)
    return task
