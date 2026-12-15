import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.runtime_probe import (Difference, ProbeError, compare, probe, read_trace,
                                 run_command, clean_environment)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.engine = self.root / "neogeo-launcher.exe"
        self.engine.touch()
        self.rom = self.root / "local.zip"
        self.rom.touch()
        self.cache = self.root / "user/cache/neogeo-launcher/recomp/1234abcd"
        self.cache.mkdir(parents=True)
        (self.cache / "game.so").write_bytes(b"synthetic fixture")
        (self.cache / "generation.txt").write_text("4")
        self.calls = []
        self.mismatch = None
        self.no_snapshot = False
        self.version = "Neo Geo Launcher 0.19"
        self.identity = "cart: diagnostic\n1234abcd"

    def fake_run(self, args, cwd, env, log, timeout):
        self.calls.append((args, env))
        self.assertEqual(cwd, self.root)
        self.assertEqual(args[0], str(self.engine))
        if "--version" in args:
            return self.version
        if "--print-id" in args:
            return self.identity
        for f in ("--mvs", "--no-card", "--no-auto-recomp", "--region", "--recomp"):
            self.assertIn(f, args)
        self.assertEqual(Path(args[args.index("--recomp") + 1]), self.cache / "game.so")
        self.assertNotIn("NGL_RANDOM_INPUT", env)
        self.assertNotIn("NGL_POKE", env)
        count = int(args[args.index("--headless") + 1])
        start = 1
        if "NGL_STATE_SAVE" in env:
            path, at = env["NGL_STATE_SAVE"].rsplit("@", 1)
            if not self.no_snapshot:
                Path(path).write_text(at)
        if "NGL_STATE_LOAD" in env:
            start = int(Path(env["NGL_STATE_LOAD"]).read_text()) + 1
        if self.mismatch == log.stem:
            changed = start + 1
        else:
            changed = -1
        lines = [f"{f} {f:08x} {int(f == changed):08x} 00000000"
                 for f in range(start, start + count)]
        Path(env["NGL_HASHLOG"]).write_text("\n".join(lines) + "\n")
        return "headless complete"

    def run_probe(self):
        return probe(self.engine, self.rom, 12, 5, runner=self.fake_run)

    def test_match_replay_and_fresh(self):
        with patch.dict(os.environ, {"NGL_RANDOM_INPUT": "2", "ngl_poke": "inherited"}):
            result = self.run_probe()
        self.assertTrue(result.passed)
        self.assertEqual(len(self.calls), 5)
        self.assertNotIn("NGL_STATE_LOAD", self.calls[2][1])
        self.assertNotIn("NGL_STATE_SAVE", self.calls[3][1])
        self.assertIn("NGL_STATE_LOAD", self.calls[4][1])
        self.assertNotIn(str(self.root), result.summary())
        self.assertIn("partial memory traces", result.summary())

    def test_fresh_divergence(self):
        self.mismatch = "fresh"
        result = self.run_probe()
        self.assertFalse(result.passed)
        self.assertEqual(result.fresh, Difference(2, ("VRAM",)))
        self.assertIsNone(result.replay)

    def test_replay_divergence(self):
        self.mismatch = "replay"
        result = self.run_probe()
        self.assertEqual(result.replay, Difference(7, ("VRAM",)))
        self.assertIsNone(result.fresh)

    def test_no_snapshot_fails(self):
        self.no_snapshot = True
        with self.assertRaisesRegex(ProbeError, "checkpoint"):
            self.run_probe()
        self.assertEqual(len(self.calls), 3)

    def test_lock_prevents_running(self):
        lock = self.cache / ".running"
        lock.write_text("test lock")
        with self.assertRaisesRegex(ProbeError, "lock"):
            self.run_probe()
        self.assertEqual(lock.read_text(), "test lock")
        self.assertEqual(len(self.calls), 2)

    def test_unprepared_stops(self):
        (self.cache / "game.so").unlink()
        with self.assertRaisesRegex(ProbeError, "Prepare"):
            self.run_probe()

    def test_unsupported_engine_or_ambiguous_id(self):
        self.version = "Neo Geo Launcher 0.20"
        with self.assertRaisesRegex(ProbeError, "0.19"):
            self.run_probe()
        self.version = "Neo Geo Launcher 0.19"
        self.identity = "1234abcd\n1234abce"
        with self.assertRaisesRegex(ProbeError, "cartridge ID"):
            self.run_probe()

    def test_invalid_parameters(self):
        with self.assertRaises(ProbeError):
            probe(self.engine, self.rom, 5, 5, runner=self.fake_run)
        self.assertEqual(self.calls, [])

    def test_trace_missing_or_invalid_records(self):
        trace = self.root / "trace.hash"
        with self.assertRaises(ProbeError):
            read_trace(trace, 1, 2)
        for contents in ("1 00000000 00000000 00000000\n",
                         "1 00000000 00000000 00000000\n1 00000000 00000000 00000000\n",
                         "1 ABCDEFGH 00000000 00000000\n2 00000000 00000000 00000000\n"):
            trace.write_text(contents)
            with self.assertRaises(ProbeError):
                read_trace(trace, 1, 2)

    def test_compare_requires_equal_lengths(self):
        with self.assertRaises(ProbeError):
            compare([], [(0,0,0)], 1)

    def test_real_process_runner_and_timeout(self):
        import sys
        log = self.root / "log.txt"
        result = run_command([sys.executable, "-c", "print('diagnostic')"],
                             self.root, clean_environment(), log, 10)
        self.assertEqual(result.strip(), "diagnostic")
        with self.assertRaisesRegex(ProbeError, "returned 3"):
            run_command([sys.executable, "-c", "raise SystemExit(3)"],
                        self.root, clean_environment(), log, 10)
        with self.assertRaisesRegex(ProbeError, "timed out"):
            run_command([sys.executable, "-c", "import time; time.sleep(3)"],
                        self.root, clean_environment(), log, 1)
