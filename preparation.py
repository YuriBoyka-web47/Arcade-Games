"""Conservative first-run fallback for the portable Neo Geo 0.19 Windows bundle."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from runtime_bundle import clean_environment


class PreparationError(ValueError):
    """An expected condition that prevents safe automatic preparation."""


@dataclass(frozen=True)
class Preparation:
    cache: Path
    args: tuple
    env: dict

    @property
    def lock(self):
        return self.cache / ".running"

    def claim(self):
        """Claim a fresh cache only. Never clear a previous translation or lock."""
        try:
            if any(self.cache.iterdir()):
                raise PreparationError(
                    "Preparation blocked: cache is not empty. Close other engine instances "
                    "and inspect the test cache before retrying.")
            # Atomic exclusive creation protects against another Arcade Games process
            # attempting the same fallback. The upstream translator takes over this
            # marker by writing its PID and normally removes it on completion.
            with self.lock.open("x", encoding="ascii") as handle:
                handle.write(str(os.getpid()))
        except OSError as exc:
            raise PreparationError("Cannot reserve the fresh cache. Check for another "
                                   "translation or a permissions problem.") from exc

    def release_unstarted(self):
        """Only undo our own reservation when the child could not be started."""
        try:
            if self.lock.read_text(encoding="ascii") == str(os.getpid()):
                self.lock.unlink()
        except (OSError, UnicodeError):
            pass

    def verify(self):
        """Check output presence. The engine validates the actual library generation."""
        try:
            library = self.cache / "game.so"
            marker = self.cache / "generation.txt"
            if self.lock.exists():
                raise PreparationError("Translator left a lock. Do not delete it automatically.")
            if (not library.is_file() or library.stat().st_size == 0
                    or not marker.is_file()
                    or not re.fullmatch(r"[1-9][0-9]*", marker.read_text(
                        encoding="ascii").strip())):
                raise PreparationError("Translator did not produce a complete native cache.")
        except (OSError, UnicodeError) as exc:
            raise PreparationError("Cannot verify native cache output.") from exc


def fallback(play_args, result):
    """Return a plan for the exact observed failure, or None for unrelated exits."""
    if result.code != 2 or result.capture_incomplete or result.truncated:
        return None
    output = result.output_tail.decode("utf-8", errors="replace")
    matches = re.findall(
        r"^Translation already running or cache not writable: (.+)$",
        output, flags=re.MULTILINE)
    if not matches:
        return None
    if len(matches) != 1 or tuple(play_args[2:]) != ("--mvs", "--free-play", "1"):
        raise PreparationError("Unrecognized preparation configuration. Review the local log.")
    engine = Path(play_args[0]).resolve().parent
    cache_home = engine / "user" / "cache"
    expected = (cache_home / "neogeo-launcher" / "recomp").resolve()
    cache = Path(matches[0].strip()).resolve()
    if (cache.parent != expected or not re.fullmatch(r"[0-9a-fA-F]{8}", cache.name)
            or not cache.is_dir()):
        raise PreparationError("Unexpected engine cache path. Automatic preparation stopped.")
    python = engine / "python" / "python.exe"
    translator = engine / "tools" / "recomp_ngcd.py"
    if not python.is_file() or not translator.is_file():
        raise PreparationError("The complete portable Windows engine bundle is required.")
    env = clean_environment()
    env["NGL_BIN_DIR"] = str(engine)
    env["XDG_CACHE_HOME"] = str(cache_home)
    return Preparation(cache, (str(python), "-I", str(translator), play_args[1],
                               "--media-only"), env)
