from __future__ import annotations

import logging
import os
import signal
import subprocess
import time
from collections.abc import Callable, Generator, Iterator
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from harnessbridge.errors import LaunchError
from harnessbridge.models import RunStatus

if TYPE_CHECKING:
    import queue

    from harnessbridge.models import RunStreamItem
    from harnessbridge.runtime.capture import RuntimeCapture

logger = logging.getLogger(__name__)


class RuntimeState(str, Enum):
    STARTING = "starting"
    RUNNING = "running"
    TERMINAL_EVENT_SEEN = "terminal_event_seen"
    STOPPING = "stopping"
    FINISHED = "finished"


def monitor_run_until_completion(
    process: subprocess.Popen[str],
    capture: RuntimeCapture,
    *,
    item_queue: queue.Queue[RunStreamItem],
    timeout: float | None,
    done_file: str | None,
    poll_interval_seconds: float,
    terminate_grace_seconds: float,
    kill_grace_seconds: float,
    set_runtime_state: Callable[[RuntimeState], None],
    current_runtime_state: Callable[[], RuntimeState],
    drain_stream_items: Callable[
        [queue.Queue[RunStreamItem]],
        Iterator[RunStreamItem],
    ],
    stop_process_group: Callable[..., Literal["exit", "sigterm", "sigkill"]],
    done_file_is_ready: Callable[[str], bool],
    wait_for_capture: Callable[[], None],
) -> Generator[RunStreamItem, None, tuple[RunStatus, str]]:
    deadline = time.monotonic() + timeout if timeout is not None else None

    while True:
        yield from drain_stream_items(item_queue)

        terminal_status, terminal_event, terminal_seen_at = (
            capture.snapshot_terminal_state()
        )
        returncode = process.poll()
        if returncode is not None:
            wait_for_capture()
            yield from drain_stream_items(item_queue)
            terminal_status, terminal_event, terminal_seen_at = (
                capture.snapshot_terminal_state()
            )
            if terminal_status is not None and terminal_event is not None:
                if current_runtime_state() is not RuntimeState.TERMINAL_EVENT_SEEN:
                    set_runtime_state(RuntimeState.TERMINAL_EVENT_SEEN)
                return terminal_status, "terminal_event_then_exit"
            status = RunStatus.SUCCEEDED if returncode == 0 else RunStatus.FAILED
            return status, "process_exit"

        if (
            terminal_status is not None
            and terminal_event is not None
            and terminal_seen_at is not None
            and current_runtime_state() is not RuntimeState.TERMINAL_EVENT_SEEN
        ):
            set_runtime_state(RuntimeState.TERMINAL_EVENT_SEEN)
        if (
            terminal_status is not None
            and terminal_event is not None
            and terminal_seen_at is not None
            and time.monotonic() >= terminal_seen_at + terminate_grace_seconds
        ):
            logger.debug("terminal event seen, stopping lingering pid=%s", process.pid)
            set_runtime_state(RuntimeState.STOPPING)
            stop_method = stop_process_group(
                process,
                terminate_grace_seconds=terminate_grace_seconds,
                kill_grace_seconds=kill_grace_seconds,
            )
            return terminal_status, f"terminal_event_then_{stop_method}"

        if done_file and done_file_is_ready(done_file):
            logger.debug("done_file detected for pid=%s", process.pid)
            set_runtime_state(RuntimeState.STOPPING)
            stop_method = stop_process_group(
                process,
                terminate_grace_seconds=terminate_grace_seconds,
                kill_grace_seconds=kill_grace_seconds,
            )
            return RunStatus.SUCCEEDED, f"done_file_then_{stop_method}"

        if deadline is not None and time.monotonic() >= deadline:
            logger.debug("timeout reached for pid=%s", process.pid)
            set_runtime_state(RuntimeState.STOPPING)
            stop_method = stop_process_group(
                process,
                terminate_grace_seconds=terminate_grace_seconds,
                kill_grace_seconds=kill_grace_seconds,
            )
            return RunStatus.TIMED_OUT, f"timeout_then_{stop_method}"

        time.sleep(poll_interval_seconds)


def done_file_is_ready(done_file: str) -> bool:
    path = Path(done_file)
    return path.exists() and path.stat().st_size > 0


def stop_process_group(
    process: subprocess.Popen[str],
    *,
    terminate_grace_seconds: float,
    kill_grace_seconds: float,
) -> Literal["exit", "sigterm", "sigkill"]:
    if process.poll() is not None:
        return "exit"

    signal_process_group(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=terminate_grace_seconds)
        return "sigterm"
    except subprocess.TimeoutExpired:
        logger.debug("SIGTERM grace period expired for pid=%s", process.pid)

    signal_process_group(process.pid, signal.SIGKILL)
    try:
        process.wait(timeout=kill_grace_seconds)
        return "sigkill"
    except subprocess.TimeoutExpired as exc:
        raise LaunchError(
            f"Failed to stop process group for pid={process.pid}."
        ) from exc


def signal_process_group(pid: int, sig: signal.Signals) -> None:
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        logger.debug("Process group already gone for pid=%s", pid)
