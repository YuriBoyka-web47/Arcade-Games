"""Supervise the external runtime without blocking the launcher UI."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
import threading
import time

# Retain the most recent output, even if translation prints a large amount.
MAX_OUTPUT = 256 * 1024
DRAIN_GRACE_SECONDS = 2.0


def exit_status(code):
    """Interpret the Neo Geo Launcher 0.19 exit contract, not all future builds."""
    if code in (0, 10):
        return "Ready — game closed normally."
    if code == 1:
        return "Engine could not load or run the game (1). Review the local diagnostic log."
    if code == 2:
        return "Engine preparation or execution failed (2). Review the local diagnostic log."
    return f"Engine ended unexpectedly ({code}). Review the local diagnostic log."


@dataclass(frozen=True)
class RunResult:
    code: int
    log_path: Path | None
    output_bytes: int
    truncated: bool
    capture_incomplete: bool
    log_error: bool
    output_tail: bytes = field(default=b"", repr=False)
    phase: str = "game"

    @property
    def status(self):
        if self.phase == "preparation":
            return ("Translator exited successfully." if self.code == 0 else
                    f"Translator failed ({self.code}). Review the local log.")
        return exit_status(self.code)

    def summary(self):
        # Intentionally exclude raw engine output, arguments, paths, and usernames.
        log = "saved locally" if self.log_path else "unavailable"
        if self.log_error:
            log = "write failed"
        return (f"Arcade Games offline diagnostics — {self.phase}\n{self.status}\n"
                f"Exit code: {self.code}\nLocal log: {log}\n"
                f"Captured bytes: {self.output_bytes}\n"
                f"Output truncated: {self.truncated}\n"
                f"Capture incomplete: {self.capture_incomplete}\n"
                "Review the local log for personal information before sharing it.")


class EngineSession:
    def __init__(self, args, log_dir, *, cwd=None, env=None, phase="game"):
        self.phase = phase
        self.started = datetime.now(timezone.utc).isoformat()
        self.log_dir = Path(log_dir)
        self._tail = bytearray()
        self._bytes = 0
        self._lock = threading.Lock()
        self._done = threading.Event()
        self._capture_error = False
        self._exited_at = None
        self._result = None
        # stderr and stdout are drained for the lifetime of the child. No shell.
        self.process = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self):
        try:
            with self.process.stdout as stream:
                while chunk := stream.read1(8192):
                    with self._lock:
                        self._bytes += len(chunk)
                        self._tail.extend(chunk)
                        if len(self._tail) > MAX_OUTPUT:
                            del self._tail[:-MAX_OUTPUT]
        except OSError:
            self._capture_error = True
        finally:
            self._done.set()

    def poll(self):
        """Nonblocking; return a RunResult once the engine and capture are finished."""
        if self._result is not None:
            return self._result
        code = self.process.poll()
        if code is None:
            return None
        now = time.monotonic()
        if self._exited_at is None:
            self._exited_at = now
        # A spawned helper could still hold the output pipe after the engine exits.
        # Never wait indefinitely on the UI thread.
        if not self._done.is_set() and now - self._exited_at < DRAIN_GRACE_SECONDS:
            return None
        incomplete = not self._done.is_set() or self._capture_error
        with self._lock:
            total, tail = self._bytes, bytes(self._tail)
        truncated = total > len(tail)
        header = (f"Arcade Games — local runtime log\nPhase: {self.phase}\nStarted (UTC): {self.started}\n"
                  f"Exit code: {code}\nCaptured bytes: {total}\n"
                  f"Truncated (tail retained): {truncated}\nCapture incomplete: {incomplete}\n"
                  "This log may contain personal paths. Review before sharing.\n\n")
        path = None
        log_error = False
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="wb", prefix="engine-", suffix=".log",
                                             dir=self.log_dir, delete=False) as handle:
                path = Path(handle.name)
                handle.write(header.encode("utf-8"))
                handle.write(tail)
        except OSError:
            log_error = True
            path = None
        self._result = RunResult(code, path, total, truncated, incomplete, log_error, tail, self.phase)
        return self._result
