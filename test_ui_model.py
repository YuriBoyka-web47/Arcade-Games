import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from library import Game
from ui_model import (load_settings, save_settings, game_key, visible_games,
                      record_recent, toggle_favorite, MAX_RECENT)


class UIModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "settings.json"
        self.a = Game(Path(self.tmp.name) / "kof97pls.zip", "Fighting arcade 97")
        self.b = Game(Path(self.tmp.name) / "mslugx.zip", "Action arcade")
        self.options = load_settings(self.path)

    def test_load_old_settings(self):
        self.path.write_text('{"folder":"games","engine":"runtime.exe"}')
        self.assertEqual(load_settings(self.path),
                         {"folder":"games","engine":"runtime.exe","favorites":[],"recent":[]})

    def test_malformed_settings(self):
        for body in ("invalid", "null", "[]", '{"folder":1,"favorites":[null,"a","a",0],"recent":7}'):
            self.path.write_text(body)
            result = load_settings(self.path)
            self.assertEqual(result["folder"], "")
            self.assertEqual(result["recent"], [])
            self.assertTrue(all(isinstance(x, str) for x in result["favorites"]))
        self.assertEqual(result["favorites"], ["a"])

    def test_search_title_and_filename(self):
        games = [self.a, self.b]
        self.assertEqual(visible_games(games, self.options, query=" 97 "), [self.a])
        self.assertEqual(visible_games(games, self.options, query="MSLUGX"), [self.b])
        self.assertEqual(visible_games(games, self.options, query="ARCADE"), [self.b, self.a])
        self.assertEqual(visible_games(games, self.options, query="missing"), [])

    def test_favorites_filter_toggle_and_persist(self):
        self.assertTrue(toggle_favorite(self.options, self.a))
        save_settings(self.path, self.options)
        loaded = load_settings(self.path)
        self.assertEqual(visible_games([self.a,self.b], loaded, "favorites"), [self.a])
        self.assertEqual(visible_games([self.b], loaded, "favorites"), [])
        self.assertFalse(toggle_favorite(loaded, self.a))
        self.assertEqual(loaded["favorites"], [])

    def test_recent_order_and_dedup(self):
        for game in (self.a, self.b, self.a):
            record_recent(self.options, game)
        self.assertEqual(self.options["recent"], [game_key(self.a), game_key(self.b)])
        self.assertEqual(visible_games([self.b, self.a], self.options, "recent"), [self.a, self.b])
        self.assertEqual(visible_games([self.b], self.options, "recent"), [self.b])

    def test_recent_bound(self):
        for i in range(MAX_RECENT + 3):
            record_recent(self.options, Game(Path(self.tmp.name) / str(i), str(i)))
        self.assertEqual(len(self.options["recent"]), MAX_RECENT)

    def test_atomic_settings_roundtrip(self):
        self.options["folder"] = "local games é"
        save_settings(self.path, self.options)
        self.assertEqual(load_settings(self.path), self.options)
        self.assertEqual(list(self.path.parent.glob("settings-*.tmp")), [])
