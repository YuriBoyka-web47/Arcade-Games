"""Exercise the UI controller without creating a Tk window or running games."""
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from engine import RunResult

launcher = SourceFileLoader("launcher_test_module",
                            str(Path(__file__).with_name("launcher.pyw"))).load_module()


def result(code, phase="game", incomplete=False):
    return RunResult(code, None, 0, False, incomplete, False, phase=phase)


def session(outcome):
    return SimpleNamespace(poll=lambda: outcome)


class LaunchFlowTests(unittest.TestCase):
    def setUp(self):
        self.ui = launcher.Launcher.__new__(launcher.Launcher)
        self.ui.root = Mock()
        self.ui.status = Mock()
        self.ui.finish = Mock()
        self.ui.preparation = None
        self.ui.preparation_run = None
        self.ui.chain_status = None
        self.ui.play_args = ["test/neogeo-launcher.exe", "local.zip", "--mvs", "--free-play", "1"]
        self.ui.child = session(result(2))
        self.plan = Mock(args=("bundled-python", "-I", "translator", "local.zip", "--media-only"),
                         env={"NGL_BIN_DIR": "test"})

    def test_auto_prepare_and_retry_only_once(self):
        prep = result(0, "preparation")
        failed_retry = result(2)
        with patch.object(launcher, "fallback", return_value=self.plan) as detect, \
             patch.object(launcher, "EngineSession", side_effect=[
                 session(prep), session(failed_retry)]) as start:
            self.ui.poll()
            self.assertIs(self.ui.preparation, self.plan)
            self.plan.claim.assert_called_once()
            self.assertEqual(start.call_args.kwargs["phase"], "preparation")
            self.ui.poll()
            self.plan.verify.assert_called_once()
            self.assertEqual(start.call_args.args[0], self.ui.play_args)
            self.ui.poll()
            detect.assert_called_once()
            self.assertEqual(start.call_count, 2)
            self.ui.finish.assert_called_once_with(failed_retry, failed_retry.status)

    def test_failed_preparation_never_retries(self):
        for outcome in (result(1, "preparation"), result(0, "preparation", True)):
            self.ui.child = session(outcome)
            self.ui.preparation = self.plan
            with patch.object(launcher, "EngineSession") as start:
                self.ui.poll()
                start.assert_not_called()
        self.plan.verify.assert_not_called()

    def test_spawn_failure_releases_reservation(self):
        with patch.object(launcher, "fallback", return_value=self.plan), \
             patch.object(launcher, "EngineSession", side_effect=OSError("fake error")):
            self.ui.poll()
        self.plan.claim.assert_called_once()
        self.plan.release_unstarted.assert_called_once()
        self.ui.finish.assert_called_once()

    def test_cached_normal_exit_not_prepared(self):
        normal = result(10)
        self.ui.child = session(normal)
        with patch.object(launcher, "fallback", return_value=None), \
             patch.object(launcher, "EngineSession") as start:
            self.ui.poll()
            start.assert_not_called()
        self.ui.finish.assert_called_once_with(normal, normal.status)
