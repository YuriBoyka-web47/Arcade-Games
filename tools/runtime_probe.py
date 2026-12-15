"""Local Neo Geo 0.19 headless repeatability and snapshot replay probe.

Only existing, locally generated libraries are used. Never sends data anywhere.
The upstream trace covers three memory regions, not the entire machine.
"""
import argparse
from dataclasses import dataclass
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile

MAX_FRAMES = 20_000
MAX_TRACE_BYTES = MAX_FRAMES * 48
VERSION = "Neo Geo Launcher 0.19"
# Frame-relative six-frame input pulses, applied by the upstream headless loop.
# A fixed script, not a guarantee of reaching gameplay in every cartridge.
PRESSES = ((120, "o"), (180, "s"), (240, "a"), (300, "R"),
           (360, "s"), (420, "a"), (480, "b"), (540, "L"))
TRACE_LINE = re.compile(r"([0-9]+) ([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8})",
                        re.IGNORECASE)


class ProbeError(RuntimeError):
    pass


@dataclass(frozen=True)
class Difference:
    frame: int
    regions: tuple[str, ...]


@dataclass(frozen=True)
class ProbeResult:
    frames: int
    checkpoint: int
    fresh: Difference | None
    replay: Difference | None

    @property
    def passed(self):
        return self.fresh is None and self.replay is None

    def summary(self):
        def describe(value):
            return ("MATCH" if value is None else
                    f"MISMATCH at frame {value.frame} ({', '.join(value.regions)})")
        return (
            "Arcade Games — Neo Geo local replay probe\n"
            f"Frames per fresh run: {self.frames}\n"
            f"Snapshot boundary: {self.checkpoint}\n"
            f"Fresh process comparison: {describe(self.fresh)}\n"
            f"Snapshot restore/replay: {describe(self.replay)}\n"
            f"Result: {'PASS (partial memory traces)' if self.passed else 'DIVERGENCE'}\n"
            "Compared CPU RAM range, VRAM and Z80 RAM only. "
            "Not proof of complete machine determinism or online compatibility."
        )


def clean_environment():
    # Reject inherited upstream test/debug controls, including save/load, poke,
    # random input, callback profiling and per-frame trace options.
    return {key: value for key, value in os.environ.items()
            if not key.upper().startswith("NGL_")}


def read_trace(path, first, last):
    """Require exactly one well-formed record for every requested frame."""
    try:
        if path.stat().st_size > MAX_TRACE_BYTES:
            raise ProbeError("Trace is unexpectedly large")
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ProbeError("Missing or unreadable headless memory trace") from exc
    if len(lines) != last - first + 1:
        raise ProbeError("Incomplete headless trace (unexpected record count)")
    rows = []
    for expected, line in enumerate(lines, first):
        match = TRACE_LINE.fullmatch(line)
        if not match or int(match[1]) != expected:
            raise ProbeError(f"Invalid or out-of-order trace at expected frame {expected}")
        rows.append(tuple(int(match[i], 16) for i in range(2, 5)))
    return rows


def compare(left, right, first):
    if len(left) != len(right):
        raise ProbeError("Cannot compare traces of different length")
    for frame, (a, b) in enumerate(zip(left, right), first):
        if a != b:
            return Difference(frame, tuple(name for name, x, y in
                              zip(("CPU RAM", "VRAM", "Z80 RAM"), a, b) if x != y))
    return None


def run_command(args, cwd, env, log_path, timeout):
    """Retain local output in a temporary file; surface only a bounded tail."""
    try:
        with log_path.open("wb") as out:
            result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=subprocess.STDOUT, timeout=timeout)
        with log_path.open("rb") as stream:
            stream.seek(max(0, log_path.stat().st_size - 65536))
            tail = stream.read().decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise ProbeError("Engine timed out. Close remaining engine processes before retrying.") from exc
    except OSError as exc:
        raise ProbeError("Could not run selected engine or access local probe files") from exc
    if result.returncode != 0:
        # Deliberately only report the exit code. Raw output can contain paths.
        raise ProbeError(f"Engine returned {result.returncode}; run the launcher diagnostics for details")
    return tail


def probe(engine, rom, frames=600, checkpoint=300, timeout=180,
          *, runner=run_command):
    if not 2 <= frames <= MAX_FRAMES or not 1 <= checkpoint < frames:
        raise ProbeError("Frames must be 2–20000 and checkpoint must be inside the run")
    if not 1 <= timeout <= 1800:
        raise ProbeError("Timeout must be 1–1800 seconds per process")
    engine = Path(engine).resolve()
    rom = Path(rom).resolve()
    if engine.name.lower() != "neogeo-launcher.exe" or not engine.is_file():
        raise ProbeError("Select the existing trusted Neo Geo Launcher Windows executable")
    if not rom.is_file() or rom.suffix.lower() not in {".zip", ".neo"}:
        raise ProbeError("Select an existing local ZIP or NEO cartridge")
    env = clean_environment()
    root = engine.parent
    with tempfile.TemporaryDirectory(prefix="arcade-probe-") as directory:
        work = Path(directory)
        # Upstream 0.19 parses snapshot filenames using '@' as separator and
        # stores them in a fixed-size buffer; reject unsuitable temp locations.
        if "@" in str(work) or len(str(work)) > 700:
            raise ProbeError("Temporary folder path is unsuitable for the 0.19 snapshot hook")

        def invoke(args, label, overrides=None):
            child_env = env.copy()
            if overrides:
                child_env.update(overrides)
            return runner([str(engine), *args], root, child_env,
                          work / (label + ".log"), timeout)

        version = invoke(["--version"], "version")
        if VERSION not in version.splitlines():
            raise ProbeError("Probe supports only the reviewed Neo Geo Launcher 0.19 release")

        identity = invoke([str(rom), "--print-id"], "identity")
        ids = [line.strip() for line in identity.splitlines()
               if re.fullmatch(r"[0-9a-fA-F]{8}", line.strip())]
        if len(ids) != 1:
            raise ProbeError("Engine did not return one valid cartridge ID")
        cache = root / "user" / "cache" / "neogeo-launcher" / "recomp" / ids[0].lower()
        library = cache / "game.so"
        if (cache / ".running").exists():
            raise ProbeError("A translation lock exists. Do not run the probe during preparation")
        if not library.is_file() or not (cache / "generation.txt").is_file():
            raise ProbeError("Prepare the game in this engine copy first; no native library detected")
        if library.stat().st_size == 0:
            raise ProbeError("The existing native library is empty")
        # Explicitly select the existing build; do not start translation.
        args = [str(rom), "--mvs", "--free-play", "1", "--region", "us",
                "--no-card", "--no-auto-recomp", "--recomp", str(library)]
        for frame, keys in PRESSES:
            if frame < frames:
                args += ["--press", f"{frame}:{keys}"]
        snapshot = work / "checkpoint.state"

        def execute(label, count, first, last, extra=None):
            trace = work / f"{label}.hash"
            overrides = {"NGL_HASHLOG": trace.as_posix()}
            if extra:
                overrides.update(extra)
            invoke([*args, "--headless", str(count)], label, overrides)
            return read_trace(trace, first, last)

        baseline = execute("baseline", frames, 1, frames,
                           {"NGL_STATE_SAVE": f"{snapshot.as_posix()}@{checkpoint}"})
        if not snapshot.is_file() or snapshot.stat().st_size == 0:
            raise ProbeError("Engine did not create the requested checkpoint")
        fresh = execute("fresh", frames, 1, frames)
        replay = execute("replay", frames - checkpoint, checkpoint + 1, frames,
                         {"NGL_STATE_LOAD": snapshot.as_posix()})
        return ProbeResult(frames, checkpoint, compare(baseline, fresh, 1),
                           compare(baseline[checkpoint:], replay, checkpoint + 1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", required=True, help="Trusted 0.19 test-copy executable")
    p.add_argument("--rom", required=True, help="Locally owned, already prepared cartridge")
    p.add_argument("--frames", type=int, default=600)
    p.add_argument("--checkpoint", type=int, default=300)
    p.add_argument("--timeout", type=int, default=180)
    options = p.parse_args()
    print("Running three headless sessions. Keep other engine instances closed…", flush=True)
    try:
        result = probe(options.engine, options.rom, options.frames,
                       options.checkpoint, options.timeout)
    except (ProbeError, OSError) as exc:
        print(f"Probe stopped: {exc if isinstance(exc, ProbeError) else 'Local file access failed'}",
              file=sys.stderr)
        return 2
    print(result.summary())
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
