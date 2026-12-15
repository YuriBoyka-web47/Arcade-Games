"""Locate the application-managed runtime without depending on the current directory."""
from pathlib import Path
import hashlib
import json
import os
import sys

BUNDLE_DIR = Path("engines/neogeo")
REQUIRED = (
    "neogeo-launcher.exe", "m68krecomp.exe", "SDL2.dll",
    "python/python.exe", "python/LICENSE.txt",
    "tcc/tcc.exe", "tcc/libtcc.dll",
    "tools/recomp_ngcd.py", "tools/recomp_z80.py",
    "src/recomp_rt.h", "src/z80_game.h", "src/rt/ngl_host.h",
    "third_party/neogeorecomp/include/neogeorecomp/cpu.h",
    "licenses/neogeo-launcher-LICENSE.txt",
)


def application_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def bundled_directory(root=None):
    return (Path(root) if root is not None else application_root()) / BUNDLE_DIR


def managed_present(root=None):
    directory = bundled_directory(root)
    return directory.exists() or directory.is_symlink()


def validate_bundle(directory):
    directory = Path(directory)
    for name in REQUIRED:
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Integrated runtime incomplete: {name}. Rebuild the development bundle.")
    for name in ("tcc/include", "tcc/lib"):
        if not (directory / name).is_dir() or not any((directory / name).iterdir()):
            raise ValueError(f"Integrated runtime incomplete: {name}.")
    return directory / "neogeo-launcher.exe"


def resolve_runtime(override="", root=None):
    """If an integrated runtime is present, never silently launch an external one."""
    if managed_present(root):
        directory = bundled_directory(root)
        exe = validate_bundle(directory)
        try:
            marker = json.loads((directory / "arcade-runtime.json").read_text(encoding="utf-8"))
            if (not isinstance(marker, dict) or marker.get("platform") != "neogeo"
                    or marker.get("adapter") != "AG-006" or marker.get("version") != "0.19"
                    or marker.get("runtime_sha256") != hashlib.sha256(exe.read_bytes()).hexdigest()):
                raise ValueError("Integrated runtime marker does not match the staged build.")
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValueError("Integrated runtime verification failed. Rebuild the development bundle.") from exc
        return exe.resolve()
    if not override:
        raise ValueError("No integrated runtime. Select a development runtime in Settings.")
    path = Path(override).absolute()
    if path.name.lower() != "neogeo-launcher.exe" or not path.is_file():
        raise ValueError("Development runtime missing. Check Settings.")
    return path


def clean_environment():
    """Do not leak engine debug/test controls or Python injection into child tools."""
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(("NGL_", "PYTHON"))}
    if sys.platform == "win32":
        # The portable tools are called by full path. Do not accidentally pass
        # a dependency check because MSYS2 or another runtime is on PATH.
        system_root = env.get("SystemRoot") or env.get("SYSTEMROOT") or r"C:\Windows"
        env = {key: value for key, value in env.items() if key.upper() != "PATH"}
        env["PATH"] = os.pathsep.join((os.path.join(system_root, "System32"), system_root))
    return env
