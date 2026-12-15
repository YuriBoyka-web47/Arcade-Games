"""Local-only library and Neo Geo Launcher command construction."""
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from dataclasses import dataclass

TITLES = {"kof97": "The King of Fighters '97",
          "kof97pls": "The King of Fighters '97 Plus",
          "kof98": "The King of Fighters '98", "mslugx": "Metal Slug X"}


@dataclass(frozen=True)
class Game:
    path: Path
    title: str


def candidate(path):
    if path.suffix.lower() == ".neo":
        with path.open("rb") as f:
            return f.read(3) == b"NEO"
    if path.suffix.lower() != ".zip":
        return False
    try:
        with ZipFile(path) as archive:
            return any(not item.is_dir() and item.file_size
                       for item in archive.infolist())
    except BadZipFile:
        return False


def scan(folder):
    games = []
    for path in Path(folder).iterdir():
        try:
            if path.is_file() and candidate(path):
                games.append(Game(path.absolute(), TITLES.get(path.stem.lower(), path.stem)))
        except OSError:
            continue
    return sorted(games, key=lambda g: g.title.casefold())


def command(engine, game):
    exe = Path(engine).absolute()
    if exe.name.lower() != "neogeo-launcher.exe" or not exe.is_file():
        raise ValueError("Select neogeo-launcher.exe from the extracted Windows release.")
    if not game.path.is_file() or not candidate(game.path):
        raise ValueError("Game missing or unreadable. Rescan the folder.")
    return [str(exe), str(game.path), "--mvs", "--free-play", "1"]
