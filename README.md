# Arcade Games

An independent Windows desktop front end for local Neo Geo cartridges. **0.0.1 prototype: offline only.** No games, BIOS, native translations or engine binaries included.

## First run on Windows 10/11 x64

1. Install [Python 3.11+](https://www.python.org/downloads/windows/) with Tcl/Tk. No pip packages are required.
2. Download and extract the complete [Neo Geo Launcher Windows x64 release](https://github.com/vornoff/neogeo-launcher/releases) to a short writable path. This adapter targets 0.19. Keep the executable with its bundled tools.
3. Extract this project. Double-click **launcher.pyw**, or open a terminal in this folder and run `py -3 launcher.pyw`.
4. Click **Set engine** and choose the trusted release's **neogeo-launcher.exe**. Click **Open folder** and choose a separate folder of your own lawfully obtained cartridges.
5. Select a file and press Enter or **Play offline**. The engine handles translation and controller mapping. First launch can take several minutes. The frontend requests arcade mode and free play.

Only top-level ZIP and NEO candidates are listed. This is not full cartridge validation; non-game archives can appear. Use a dedicated folder. Game names for kof97pls, kof98 and mslugx are filename aliases, not compatibility guarantees. Other files display by stem. Settings stay in %LOCALAPPDATA%/ArcadeGames/settings.json. The engine manages its own cache and saves. Only select executables and games you trust.

## Development

Run `python -m unittest -v` from this directory. Fixtures are synthetic. Windows smoke test: choose an engine, scan a folder with spaces, launch a known working cartridge, close it, verify launch re-enables, then restart and check paths persist.

Next: verify offline boot, expose deterministic frame stepping and snapshots in a separate native adapter, test two local processes, then add rollback, private room codes and public lobbies. An external executable alone cannot provide rollback.

## Credits

[vornoff/neogeo-launcher](https://github.com/vornoff/neogeo-launcher) is the external runtime (0.19, 34b670f). [tmcleroy/cps2recomp](https://github.com/tmcleroy/cps2recomp) is a networking design reference (2.6.0, 775948d). Neither project's code or artwork is bundled. Unofficial, not affiliated with SNK or either project. Keep ROMs and generated files outside this repository.
