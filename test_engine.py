import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from engine import EngineSession, MAX_OUTPUT, exit_status


class EngineTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.logs = Path(folder.name) / "logs with spaces"

    def run_child(self, script):
        session = EngineSession([sys.executable, "-c", script], self.logs)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            result = session.poll()
            if result is not None:
                return result
            time.sleep(.01)
        if session.process.poll() is None:
            session.process.kill()
            session.process.wait()
        self.fail("Fake engine did not finish in time")

    def test_exit_contract(self):
        self.assertEqual(exit_status(0), exit_status(10))
        self.assertIn("(1)", exit_status(1))
        self.assertIn("(2)", exit_status(2))
        self.assertIn("unexpectedly", exit_status(113))
        result = self.run_child("raise SystemExit(10)")
        self.assertEqual(result.code, 10)
        self.assertIn("normally", result.status)
        self.assertTrue(result.log_path.is_file())

    def test_capture_both_streams(self):
        result = self.run_child("import sys; print('game booted'); print('private-path diagnostic', file=sys.stderr); sys.exit(2)")
        text = result.log_path.read_text(encoding="utf-8")
        self.assertIn("game booted", text)
        self.assertIn("private-path diagnostic", text)
        self.assertIn("Exit code: 2", text)
        self.assertNotIn("private-path", result.summary())
        self.assertNotIn(str(self.logs), result.summary())
        self.assertFalse(result.capture_incomplete)

    def test_large_output_keeps_tail(self):
        result = self.run_child(f"import sys; sys.stdout.buffer.write(b'x'*{MAX_OUTPUT * 3}+b'FINAL-MESSAGE')")
        self.assertTrue(result.truncated)
        self.assertTrue(result.log_path.read_bytes().endswith(b"FINAL-MESSAGE"))
        self.assertLessEqual(result.log_path.stat().st_size, MAX_OUTPUT + 1024)
        self.assertEqual(result.output_bytes, MAX_OUTPUT * 3 + len(b"FINAL-MESSAGE"))

    def test_log_directory_unavailable(self):
        self.logs.write_text("not a directory")
        result = self.run_child("print('hello')")
        self.assertEqual(result.code, 0)
        self.assertTrue(result.log_error)
        self.assertIsNone(result.log_path)

    def test_running_process(self):
        session = EngineSession([sys.executable, "-c", "import time; time.sleep(.3)"], self.logs)
        self.assertIsNone(session.poll())
        session.process.wait(timeout=5)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            result = session.poll()
            if result is not None:
                self.assertEqual(result.code, 0)
                self.assertIs(session.poll(), result)
                return
            time.sleep(.01)
        self.fail("capture did not finish")
