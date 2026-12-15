"""Local launcher preferences and library filtering; no network or game data."""
import json
import os
from pathlib import Path
import tempfile

MAX_FAVORITES = 5000
MAX_RECENT = 30


def game_key(game):
    return os.path.normcase(str(game.path.absolute()))


def _unique_strings(value, limit):
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(v for v in value if isinstance(v, str) and v))[:limit]


def load_settings(path):
    defaults = {"folder": "", "engine": "", "favorites": [], "recent": []}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return defaults
    except (OSError, ValueError, UnicodeError):
        return defaults
    for key in ("folder", "engine"):
        if isinstance(data.get(key), str):
            defaults[key] = data[key]
    defaults["favorites"] = _unique_strings(data.get("favorites"), MAX_FAVORITES)
    defaults["recent"] = _unique_strings(data.get("recent"), MAX_RECENT)
    return defaults


def save_settings(path, options):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix="settings-", suffix=".tmp", delete=False) as out:
            pending = Path(out.name)
            json.dump(options, out, ensure_ascii=False, indent=2)
        os.replace(pending, path)
    finally:
        if pending is not None:
            try:
                pending.unlink(missing_ok=True)
            except OSError:
                pass


def toggle_favorite(options, game):
    key = game_key(game)
    favorites = options["favorites"]
    if key in favorites:
        favorites.remove(key)
        return False
    if len(favorites) >= MAX_FAVORITES:
        raise ValueError("Favorites limit reached.")
    favorites.append(key)
    return True


def record_recent(options, game):
    key = game_key(game)
    options["recent"] = [key] + [v for v in options["recent"] if v != key]
    del options["recent"][MAX_RECENT:]


def visible_games(games, options, view="all", query=""):
    needle = query.strip().casefold()
    favorites = set(options["favorites"])
    recent = {key: i for i, key in enumerate(options["recent"])}
    result = [g for g in games
              if (not needle or needle in g.title.casefold() or needle in g.path.name.casefold())
              and (view != "favorites" or game_key(g) in favorites)
              and (view != "recent" or game_key(g) in recent)]
    if view == "recent":
        result.sort(key=lambda g: recent[game_key(g)])
    else:
        result.sort(key=lambda g: (g.title.casefold(), game_key(g)))
    return result
