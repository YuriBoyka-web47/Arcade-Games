import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from library import scan, command


class LibraryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "Games & more"
        self.folder.mkdir()
        self.game = self.folder / "kof97pls.ZIP"
        with ZipFile(self.game, "w") as z:
            z.writestr("dummy", b"test")

    def test_filter(self):
        (self.folder / "broken.zip").write_bytes(b"invalid")
        (self.folder / "fake.neo").write_bytes(b"invalid")
        (self.folder / "other.neo").write_bytes(b"NEO" + bytes(512))
        self.assertEqual({g.path.name for g in scan(self.folder)}, {"kof97pls.ZIP", "other.neo"})

    def test_kof97_standard_alias(self):
        standard = self.folder / "kof97.zip"
        with ZipFile(standard, "w") as z:
            z.writestr("dummy", b"test")
        games = {g.path.stem.lower(): g.title for g in scan(self.folder)}
        self.assertEqual(games["kof97"], "The King of Fighters '97")
        self.assertIn("Plus", games["kof97pls"])

    def test_arguments(self):
        game, = scan(self.folder)
        self.assertIn("Plus", game.title)
        exe = self.folder / "neogeo-launcher.exe"
        with self.assertRaises(ValueError):
            command(exe, game)
        exe.touch()
        self.assertEqual(command(exe, game), [str(exe), str(self.game), "--mvs", "--free-play", "1"])
        self.game.unlink()
        with self.assertRaises(ValueError):
            command(exe, game)
