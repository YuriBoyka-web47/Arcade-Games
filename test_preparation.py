from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engine import RunResult
from preparation import fallback, PreparationError


class PreparationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.engine = Path(temp.name) / "engine with spaces"
        self.cache = self.engine / "user/cache/neogeo-launcher/recomp/1234abcd"
        self.cache.mkdir(parents=True)
        for file in ("python/python.exe", "tools/recomp_ngcd.py", "neogeo-launcher.exe"):
            path = self.engine / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        self.args = [str(self.engine / "neogeo-launcher.exe"), "local cartridge.zip",
                     "--mvs", "--free-play", "1"]
        output = ("Translation already running or cache not writable: "
                  + str(self.cache) + "\r\n").encode()
        self.result = RunResult(2, None, len(output), False, False, False, output)

    def test_verified_command_and_environment(self):
        plan = fallback(self.args, self.result)
        self.assertEqual(plan.cache, self.cache)
        self.assertEqual(plan.args, (str(self.engine / "python/python.exe"), "-I",
                                     str(self.engine / "tools/recomp_ngcd.py"),
                                     self.args[1], "--media-only"))
        self.assertEqual(plan.env["NGL_BIN_DIR"], str(self.engine))
        self.assertEqual(plan.env["XDG_CACHE_HOME"], str(self.engine / "user/cache"))

    def test_unrelated_exit_or_incomplete_capture_not_retried(self):
        for result in (replace(self.result, code=10), replace(self.result, code=1),
                       replace(self.result, capture_incomplete=True),
                       replace(self.result, truncated=True),
                       replace(self.result, output_tail=b"unrelated error")):
            self.assertIsNone(fallback(self.args, result))

    def test_unexpected_cache_path_rejected(self):
        result = replace(self.result, output_tail=(
            b"Translation already running or cache not writable: "
            + str(self.cache.parent.parent / "1234abcd").encode()))
        with self.assertRaises(PreparationError):
            fallback(self.args, result)

    def test_existing_lock_is_never_removed(self):
        plan = fallback(self.args, self.result)
        plan.lock.write_text("123")
        with self.assertRaises(PreparationError):
            plan.claim()
        self.assertEqual(plan.lock.read_text(), "123")

    def test_existing_partial_cache_is_never_modified(self):
        data = self.cache / "game.so"
        data.write_bytes(b"previous build")
        with self.assertRaises(PreparationError):
            fallback(self.args, self.result).claim()
        self.assertEqual(data.read_bytes(), b"previous build")

    def test_reservation_and_release_only_on_spawn_failure(self):
        first = fallback(self.args, self.result)
        second = fallback(self.args, self.result)
        first.claim()
        self.assertEqual(first.lock.read_text(), str(os.getpid()))
        with self.assertRaises(PreparationError):
            second.claim()
        first.release_unstarted()
        self.assertFalse(first.lock.exists())

    def test_release_preserves_different_owner(self):
        plan = fallback(self.args, self.result)
        plan.claim()
        plan.lock.write_text("other owner")
        plan.release_unstarted()
        self.assertEqual(plan.lock.read_text(), "other owner")

    def test_verify_requires_artifacts_and_no_lock(self):
        plan = fallback(self.args, self.result)
        with self.assertRaises(PreparationError):
            plan.verify()
        (self.cache / "game.so").write_bytes(b"synthetic module")
        (self.cache / "generation.txt").write_text("2\n")
        plan.verify()
        plan.lock.touch()
        with self.assertRaises(PreparationError):
            plan.verify()

    def test_missing_bundled_tool(self):
        (self.engine / "python/python.exe").unlink()
        with self.assertRaises(PreparationError):
            fallback(self.args, self.result)
