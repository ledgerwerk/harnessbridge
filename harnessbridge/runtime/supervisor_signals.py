from __future__ import annotations

import ctypes
import signal
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import FrameType

SignalHandler = Callable[[int, FrameType | None], object] | int | None


class RunInterrupted(KeyboardInterrupt):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def parent_death_preexec_fn() -> Callable[[], None] | None:
    if not sys.platform.startswith("linux"):
        return None
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        prctl = libc.prctl
    except (AttributeError, OSError):
        return None

    prctl.argtypes = [
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_ulong,
    ]
    prctl.restype = ctypes.c_int

    def configure_parent_death_signal() -> None:
        prctl(1, int(signal.SIGTERM), 0, 0, 0)

    return configure_parent_death_signal


def interrupted_completion_method(
    reason: str,
    stop_method: str | None,
) -> str:
    suffix = stop_method or "unknown"
    return f"{reason}_then_{suffix}"


@contextmanager
def install_active_run_signal_handlers(
    *,
    run_interrupted_cls: type[RunInterrupted],
) -> Iterator[None]:
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    previous_handlers: dict[signal.Signals, SignalHandler] = {}
    handled_signals = [signal.SIGINT, signal.SIGTERM]
    sighup = getattr(signal, "SIGHUP", None)
    if sighup is not None:
        handled_signals.append(sighup)

    def handle_signal(signum: int, frame: object | None) -> None:
        del frame
        raise run_interrupted_cls(signal_reason(signum))

    try:
        for handled_signal in handled_signals:
            previous_handlers[handled_signal] = signal.getsignal(handled_signal)
            signal.signal(handled_signal, handle_signal)
        yield
    finally:
        for handled_signal, previous_handler in previous_handlers.items():
            signal.signal(
                handled_signal,
                previous_handler,
            )


def signal_reason(signum: int) -> str:
    if signum == signal.SIGINT:
        return "sigint"
    if signum == signal.SIGTERM:
        return "sigterm"
    sighup = getattr(signal, "SIGHUP", None)
    if sighup is not None and signum == sighup:
        return "sighup"
    return f"signal_{signum}"
