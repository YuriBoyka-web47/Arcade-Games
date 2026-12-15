import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import prepare_neogeo_source as stage


class SourcePatchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "clean"
        self.source.mkdir()
        self.output = self.root / "patched"
        (self.source / "src").mkdir()
        (self.source / "src" / "main.c").write_bytes(b"original")
        (self.source / "LICENSE").write_bytes(b"original license")
        (self.source / "user").mkdir()
        (self.source / "user" / "settings").write_bytes(b"private")
        (self.source / "third_party").mkdir()
        (self.source / "third_party" / "LICENSE").write_bytes(b"third party")
        self.expected = {name: hashlib.sha256((self.source / name).read_bytes()).hexdigest()
                         for name in ("src/main.c", "LICENSE")}

    def test_new_copy_preserves_source_and_licenses(self):
        with patch.object(stage, "EXPECTED", self.expected), \
             patch.object(stage, "transform", return_value={"src/main.c": "patched", "LICENSE": "wrong"}):
            stage.prepare(self.source, self.output)
        self.assertEqual((self.source / "src/main.c").read_bytes(), b"original")
        self.assertEqual((self.output / "src/main.c").read_bytes(), b"patched")
        self.assertEqual((self.output / "LICENSE").read_bytes(), b"original license")
        self.assertEqual((self.output / "third_party/LICENSE").read_bytes(), b"third party")
        self.assertTrue((self.output / "src/ag_replay.c").is_file())
        self.assertFalse((self.output / "user").exists())

    def test_tampered_file_stops_before_copy(self):
        (self.source / "src/main.c").write_text("changed")
        with patch.object(stage, "EXPECTED", self.expected):
            with self.assertRaisesRegex(ValueError, "differs"):
                stage.prepare(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_existing_or_nested_destination_refused(self):
        self.output.mkdir()
        with self.assertRaises(ValueError):
            stage.prepare(self.source, self.output)
        with self.assertRaises(ValueError):
            stage.prepare(self.source, self.source / "nested")

    def test_anchors_must_be_unique(self):
        self.assertEqual(stage.replace_once("abc", "b", "B"), "aBc")
        for text in ("cc", "bb"):
            with self.assertRaises(ValueError):
                stage.replace_once(text, "b", "B")
