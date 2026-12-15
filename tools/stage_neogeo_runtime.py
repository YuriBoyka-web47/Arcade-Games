"""Stage the verified AG-006 build with trusted 0.19 portable dependencies.

Developer-only. No downloads, no games, no previous runtime user data.
Never overwrite an existing bundle.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime_bundle import (application_root, bundled_directory, validate_bundle,
                            clean_environment)
from tools.prepare_neogeo_source import PIN

# Digests of the four exact files produced by the reviewed AG-006 overlay.
PATCHED_FILES = {
    "CMakeLists.txt": "1d58d0f99addfce8009cc82038ff39d55a04a452aaa76c676795d858e25953e5",
    "src/main.c": "8fb2a60e985fda49fbfbd3d56e177dff475632d06b574ddaa9935fe5f6c2cbe3",
    "src/savestate.h": "04f70a2b20efe6193d013bd29f80c52573ebb487c35934f42058a1c07fd79cec",
    "src/savestate.c": "2afa29c216fc72c78215e120c17e5e21e8fe8a97eda28eef068eb76830cbc515",
    "LICENSE": "fb2269e9e8586cacc2bc5db2bb660c721d0c36ff5768d17dac03afe7f4a248f4",
}

# Only known Windows distribution components are selected from the trusted
# portable installation. Do not copy its executables, cache, settings or saves.
OPTIONAL_DLLS = ("SDL3.dll", "libgcc_s_seh-1.dll",
                 "libstdc++-6.dll", "libwinpthread-1.dll")
SOURCE_FILES = ("tools/recomp_ngcd.py", "tools/recomp_z80.py",
                "src/recomp_rt.h", "src/z80_game.h",
                "src/rt/ngl_host.h", "src/rt/ngl_host_impl.h",
                "src/rt/neogeorecomp/bus.h",
                "third_party/neogeorecomp/include/neogeorecomp/bus.h",
                "third_party/neogeorecomp/include/neogeorecomp/cpu.h",
                "third_party/neogeorecomp/include/neogeorecomp/neogeo.h",
                "third_party/neogeorecomp/include/neogeorecomp/recomp.h")
# Avoid the upstream self-updater: a user must not replace the adapted runtime
# with an unmodified build. It is not needed for direct gameplay.
PORTABLE_DIRS = {
    "python": {".exe", ".dll", ".pyd", ".zip", "._pth", ".txt", ".cat"},
    "tcc": {".exe", ".dll", ".h", ".a", ".def", ".txt", ".md", ".inc"},
    "licenses": {".txt", ".md", ".license", ""},
}


def safe_file(path):
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or path.is_symlink()
            or getattr(info, "st_file_attributes", 0) & 0x400):
        raise ValueError(f"Refusing linked or nonregular file: {path.name}")
    if not info.st_size:
        raise ValueError(f"Empty required file: {path.name}")


def safe_dir(path):
    info = path.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(info.st_mode) or path.is_symlink()
            or getattr(info, "st_file_attributes", 0) & 0x400):
        raise ValueError(f"Refusing linked or nonregular directory: {path.name}")


def copy_file(src, dest):
    safe_file(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def copy_tree(src, dest, suffixes):
    safe_dir(src)
    dest.mkdir(parents=True, exist_ok=True)
    for item in sorted(src.iterdir()):
        info = item.stat(follow_symlinks=False)
        if item.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"Refusing linked entry: {item.name}")
        if stat.S_ISDIR(info.st_mode):
            # Runtime dependency trees have no user data. Skip unexpected
            # mutable directories even if someone added them to a template.
            if item.name.lower() in {"user", "roms", "cache", "saves", "__pycache__", "site-packages"}:
                continue
            copy_tree(item, dest / item.name, suffixes)
        elif item.suffix.lower() in suffixes:
            # Only the trusted embedded Python distribution may contain a ZIP
            # (standard library), not arbitrary archives or game media.
            if item.suffix.lower() == ".zip" and not (
                    src.name == "python" and item.name.startswith("python") and
                    item.stem[6:].isdigit()):
                continue
            # Some upstream notice files can be empty; don't include them.
            if info.st_size:
                copy_file(item, dest / item.name)


def run_probe(exe, args):
    completed = subprocess.run([str(exe), *args], cwd=exe.parent,
                               env=clean_environment(), stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=45)
    return completed.returncode, (completed.stdout + completed.stderr).decode(
        "utf-8", errors="replace").strip()


def verify_stage(directory):
    exe = validate_bundle(directory)
    code, output = run_probe(exe, ["--version"])
    if code != 0 or output != "Neo Geo Launcher 0.19":
        raise ValueError("Staged runtime failed the 0.19 version check. Check DLLs and build.")
    code, output = run_probe(exe, ["--ag-memory-replay-at", "1"])
    if code != 2 or "AG replay requires an explicit native library, headless MVS and no card" not in output:
        raise ValueError("Staged executable lacks the tested AG-006 replay adapter.")
    code, output = run_probe(directory / "python/python.exe",
                              ["-I", "-c", "import zipfile, ctypes, concurrent.futures; print('AG_PY_OK')"])
    if code != 0 or output != "AG_PY_OK":
        raise ValueError("Bundled translator Python cannot start.")
    # Version/CLI checks initialize empty user directories. Remove the newly
    # created probe-only tree before publishing; never touch original caches.
    probe_data = directory / "user"
    if probe_data.exists():
        shutil.rmtree(probe_data)


def overlaps(a, b):
    return a == b or a in b.parents or b in a.parents


def check_source(source):
    for name, expected in PATCHED_FILES.items():
        file = source / name
        safe_file(file)
        if hashlib.sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Patched source differs from AG-006: {name}")
    adapter = Path(__file__).resolve().parents[1] / "adapter/neogeo"
    for name in ("ag_replay.c", "ag_replay.h"):
        if (source / "src" / name).read_bytes() != (adapter / name).read_bytes():
            raise ValueError("Source adapter does not match AG-006.")


def stage(template, source, destination, *, build=None):
    if Path(destination).exists() or Path(destination).is_symlink():
        raise ValueError("Destination already exists; refusing to overwrite.")
    template, source, destination = map(lambda p: Path(p).resolve(),
                                       (template, source, destination))
    build = Path(build).resolve() if build else source / "build"
    if destination.exists() or any(overlaps(destination, x) for x in (template, source, build)):
        raise ValueError("Destination must be new and separate from every input.")
    safe_dir(template)
    safe_dir(source)
    safe_dir(build)
    if (source / "VERSION").read_text(encoding="ascii").strip() != "0.19":
        raise ValueError("Expected the patched 0.19 source tree.")
    check_source(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Stage into a new temporary sibling. Publish only after all probes pass.
    temp = Path(tempfile.mkdtemp(prefix=".ag-stage-", dir=destination.parent))
    try:
        for name in ("neogeo-launcher.exe", "m68krecomp.exe"):
            copy_file(build / name, temp / name)
        copy_file(template / "SDL2.dll", temp / "SDL2.dll")
        for name in OPTIONAL_DLLS:
            if (template / name).exists():
                copy_file(template / name, temp / name)
        for name, suffixes in PORTABLE_DIRS.items():
            copy_tree(template / name, temp / name, suffixes)
        for name in SOURCE_FILES:
            copy_file(source / name, temp / name)
        copy_file(source / "LICENSE", temp / "licenses/neogeo-launcher-LICENSE.txt")
        # Font is used by the existing runtime's own settings/overlay.
        for name in ("PressStart2P-Regular.ttf", "OFL.txt"):
            copy_file(source / "third_party/fonts" / name, temp / "fonts" / name)
        for path in ("README.md", "docs/MANUAL.md"):
            copy_file(source / path, temp / Path(path).name)
        verify_stage(temp)
        marker = {"platform": "neogeo", "source_commit": PIN,
                  "adapter": "AG-006", "version": "0.19",
                  "runtime_sha256": hashlib.sha256(
                      (temp / "neogeo-launcher.exe").read_bytes()).hexdigest(),
                  "development_only": True}
        (temp / "arcade-runtime.json").write_text(json.dumps(marker, indent=2) + "\n",
                                                  encoding="utf-8")
        if destination.exists():
            raise ValueError("Destination appeared during staging; refusing to overwrite.")
        temp.rename(destination)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", required=True, help="Trusted complete matching 0.19 Windows bundle")
    parser.add_argument("--source", required=True, help="Patched AG-006 source with completed build")
    parser.add_argument("--build", help="Override source/build")
    args = parser.parse_args()
    if os.name != "nt":
        parser.exit(2, "Staging checks require Windows.\n")
    try:
        stage(args.template, args.source, bundled_directory(application_root()), build=args.build)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"Staging stopped: {exc}\n")
    print("Integrated Neo Geo development runtime staged successfully.")
    print("Version, AG-006 capability and embedded Python checks passed.")
    print("No previous game data or caches copied. Start Arcade Games and test a fresh launch.")


if __name__ == "__main__":
    main()
