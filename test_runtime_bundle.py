"""Synthetic fixtures for integrated discovery and staging; no game data."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from runtime_bundle import (REQUIRED, resolve_runtime, managed_present,
                            bundled_directory, clean_environment)
from tools import stage_neogeo_runtime as staging


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "app"
        self.root.mkdir()
        self.directory = bundled_directory(self.root)
        self.external = self.root / "external/neogeo-launcher.exe"
        self.write(self.external)

    @staticmethod
    def write(file, content=b"synthetic fixture"):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)

    def build_fixture(self):
        for name in REQUIRED + ("tcc/include/test.h", "tcc/lib/test.a"):
            self.write(self.directory / name)
        exe = self.directory / "neogeo-launcher.exe"
        self.write(self.directory / "arcade-runtime.json", json.dumps({
            "platform": "neogeo", "adapter": "AG-006", "version": "0.19",
            "runtime_sha256": hashlib.sha256(exe.read_bytes()).hexdigest()
        }).encode())
        return exe


class RuntimeBundleTests(Fixture):
    def test_external_development_fallback(self):
        self.assertFalse(managed_present(self.root))
        self.assertEqual(resolve_runtime(str(self.external), self.root), self.external)
        with self.assertRaises(ValueError):
            resolve_runtime("", self.root)

    def test_managed_preferred_without_changing_saved_setting(self):
        exe = self.build_fixture()
        self.assertTrue(managed_present(self.root))
        self.assertEqual(resolve_runtime(str(self.external), self.root), exe)
        self.assertEqual(resolve_runtime(root=self.root), exe)

    def test_partial_bundle_never_falls_back(self):
        self.directory.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            resolve_runtime(str(self.external), self.root)

    def test_changed_executable_or_missing_marker_blocked(self):
        exe = self.build_fixture()
        exe.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "verification failed"):
            resolve_runtime(str(self.external), self.root)
        self.build_fixture()
        (self.directory / "arcade-runtime.json").unlink()
        with self.assertRaises(ValueError):
            resolve_runtime(str(self.external), self.root)

    @unittest.skipUnless(os.name == "nt", "Windows PATH isolation")
    def test_windows_does_not_inherit_development_path(self):
        with patch.dict(os.environ, {"PATH": "C:\\msys64\\ucrt64\\bin", "SystemRoot": r"C:\Windows"},
                        clear=True):
            self.assertNotIn("msys64", clean_environment()["PATH"].lower())
            self.assertIn("System32", clean_environment()["PATH"])

    def test_environment_cleaning(self):
        with patch.dict(os.environ, {"nGl_TEST": "oops", "PYTHONPATH": "oops",
                                     "AG_TEST_KEEP": "yes"}, clear=True):
            env = clean_environment()
            self.assertEqual(env["AG_TEST_KEEP"], "yes")
            self.assertNotIn("nGl_TEST", env)
            self.assertNotIn("PYTHONPATH", env)


class StageTests(Fixture):
    def setUp(self):
        super().setUp()
        self.template = self.root.parent / "old runtime"
        self.source = self.root.parent / "adapted source"
        self.build = self.source / "build"
        for name in ("neogeo-launcher.exe", "m68krecomp.exe"):
            self.write(self.build / name, b"new fixture")
            self.write(self.template / name, b"old fixture")
        for name in ("SDL2.dll", "python/python.exe", "python/LICENSE.txt",
                     "python/python315.zip", "python/roms.zip", "tcc/tcc.exe",
                     "tcc/libtcc.dll", "tcc/include/test.h", "tcc/lib/test.a",
                     "licenses/tinycc.txt", "user/cache/game.so", "private.zip",
                     "tcc/user/secret.txt", "python/cache/private.txt"):
            self.write(self.template / name)
        for name in staging.SOURCE_FILES + ("LICENSE", "README.md", "docs/MANUAL.md",
                                            "third_party/fonts/PressStart2P-Regular.ttf",
                                            "third_party/fonts/OFL.txt"):
            self.write(self.source / name)
        self.write(self.source / "VERSION", b"0.19\n")

    def test_stage_isolated_and_prefers_new_binary(self):
        with patch.object(staging, "check_source"), patch.object(staging, "verify_stage"):
            staging.stage(self.template, self.source, self.directory)
        self.assertEqual((self.directory / "neogeo-launcher.exe").read_bytes(), b"new fixture")
        self.assertEqual((self.template / "neogeo-launcher.exe").read_bytes(), b"old fixture")
        for path in ("user", "private.zip", "python/roms.zip", "python/cache", "tcc/user"):
            self.assertFalse((self.directory / path).exists())
        self.assertTrue((self.directory / "python/python315.zip").is_file())
        self.assertEqual(resolve_runtime(str(self.external), self.root),
                         self.directory / "neogeo-launcher.exe")

    def test_existing_destination_and_input_overlap_refused(self):
        self.directory.mkdir(parents=True)
        for destination in (self.directory, self.template / "new", self.source / "new"):
            with self.assertRaises(ValueError):
                staging.stage(self.template, self.source, destination)

    def test_failed_probe_leaves_no_partial_runtime(self):
        with patch.object(staging, "check_source"), patch.object(
                staging, "verify_stage", side_effect=ValueError("missing DLL")):
            with self.assertRaisesRegex(ValueError, "missing DLL"):
                staging.stage(self.template, self.source, self.directory)
        self.assertFalse(self.directory.exists())
        self.assertFalse(list(self.directory.parent.glob(".ag-stage-*")))

    def test_missing_dependency_stops_before_publish(self):
        (self.template / "SDL2.dll").unlink()
        with patch.object(staging, "check_source"):
            with self.assertRaises(OSError):
                staging.stage(self.template, self.source, self.directory)
        self.assertFalse(self.directory.exists())

    def test_unreviewed_source_is_rejected(self):
        with self.assertRaises((OSError, ValueError)):
            staging.stage(self.template, self.source, self.directory)
        self.assertFalse(self.directory.exists())

    def test_capability_verification_and_probe_user_cleanup(self):
        self.build_fixture()
        self.write(self.directory / "user/tmp/probe")
        with patch.object(staging, "run_probe", side_effect=[
                (0, "Neo Geo Launcher 0.19"),
                (2, "AG replay requires an explicit native library, headless MVS and no card"),
                (0, "AG_PY_OK")]):
            staging.verify_stage(self.directory)
        self.assertFalse((self.directory / "user").exists())
        with patch.object(staging, "run_probe", side_effect=[
                (0, "Neo Geo Launcher 0.19"), (1, "unknown")]):
            with self.assertRaisesRegex(ValueError, "lacks the tested"):
                staging.verify_stage(self.directory)

    def test_linked_dependency_refused(self):
        target = self.template / "python/extra.dll"
        try:
            target.symlink_to(self.external)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks not available")
        with patch.object(staging, "check_source"):
            with self.assertRaisesRegex(ValueError, "linked"):
                staging.stage(self.template, self.source, self.directory)
        self.assertFalse(self.directory.exists())
