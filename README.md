# Arcade Games

An independent Windows desktop front end for local Neo Geo cartridges. **AG-008 integrated runtime development preview: offline only.** The source repository includes no games, BIOS, native translations or engine binaries.

## External runtime fallback (development only, Windows 10/11 x64)

1. Install [Python 3.11+](https://www.python.org/downloads/windows/) with Tcl/Tk. No pip packages are required.
2. Download and extract the complete [Neo Geo Launcher Windows x64 release](https://github.com/vornoff/neogeo-launcher/releases) to a short writable path. This adapter targets 0.19. Keep the executable with its bundled tools.
3. Extract this project. Double-click **launcher.pyw**, or open a terminal in this folder and run `py -3 launcher.pyw`.
4. Open **Settings → Neo Geo runtime → Browse** and choose the trusted release's **neogeo-launcher.exe**. Click **Choose folder** and choose a separate folder of your own lawfully obtained cartridges.
5. Select a file and press Enter or **Play offline**. The engine handles translation and controller mapping. First launch can take several minutes. The frontend requests arcade mode and free play.

Only top-level ZIP and NEO candidates are listed. This is not full cartridge validation; non-game archives can appear. Use a dedicated folder. Game names for kof97, kof97pls, kof98 and mslugx are filename aliases, not compatibility guarantees. Other files display by stem. Settings stay in %LOCALAPPDATA%/ArcadeGames/settings.json. The engine manages its own cache and saves. Only select executables and games you trust.

## Diagnostics (v0.2 preview)

After the game exits, exit codes 0 and 10 are treated as normal closure for the 0.19 runtime. Other exit codes surface a status and **Open local log**. The log merges stdout/stderr and retains at most 256 KiB of runtime output (plus its header), under `%LOCALAPPDATA%/ArcadeGames/logs`. Logs are local and may contain private paths. **Copy diagnostic summary** excludes raw output and paths; nothing is uploaded automatically. Close the engine before closing Arcade Games to allow log capture. Logs are written after engine exit; older logs can be removed manually.

## First-run preparation (v0.3 preview)

The portable Windows 0.19 engine's direct launch can report exit 2 with “Translation already running or cache not writable” on an empty cache. The frontend now recognizes this exact diagnostic, verifies the reported path is an existing per-cartridge directory under the selected bundle’s portable cache, and reserves it exclusively if empty. It invokes the selected bundle's own Python and media-only translator, using the matching binary directory and portable cache environment. If preparation exits successfully, produces a nonempty native library and a generation marker, and clears its lock, the frontend retries the original game command once. The engine still validates and loads the native library.

Keep the original engine library UI and any other engine instances closed during preparation. The upstream library UI does not share a guaranteed atomic locking protocol with this adapter. The fallback refuses nonempty caches, existing locks and unexpected paths; it does not repair corrupted/stale caches or delete existing generated files. It does not modify your game archives. Logs for both phases remain local, and the copyable summary reports both when preparation runs. If it stops, inspect the local diagnostics instead of deleting cache files.

The input bundle must be a complete trusted 0.19 portable Windows distribution. The manual bundled translator command has succeeded on a clean Windows test copy; automatic fallback still needs its first clean Windows integration test. Existing game compatibility and intermittent native-runtime stability remain separate concerns.

## Runtime replay integration (AG-005 development test)

We are taking an integration-first approach: retain the Neo Geo 0.19 engine, adapt its frame/snapshot seam for online play, and keep CPS-2 as a second backend and networking reference. The separate experimental independent diagnostic core is not a prerequisite; no full scratch CPU rewrite is planned. Direct use of GPL-covered CPS-2 source requires a deliberate distribution/license decision; this change copies no CPS-2 or Neo Geo source code.

The local probe exercises Neo Geo's existing headless interfaces. Close all other engine instances and use a separate, trusted portable test engine copy with a cartridge you have already prepared. From this project folder, run:

```powershell
python tools/runtime_probe.py --engine "C:\path\to\test-engine\neogeo-launcher.exe" --rom "C:\path\to\local\cartridge.zip"
```

It runs two independent fresh 600-frame sessions, saves a checkpoint at frame 300 in the first session, then runs a third process that restores and replays the remaining 300 frames. A fixed input script is used (not guaranteed to reach gameplay). Headless mode, no memory card or persistent MVS backup, explicit existing native library and disabled automatic translation minimize interference. Temporary state and hash traces remain local and are removed afterward. It refuses a locked/missing cache, incomplete traces or an incompatible engine version. The summary reports the earliest mismatch in the three memory-region hashes, not raw traces or paths. Exit 0 means these **partial** traces match; 1 means divergence; 2 means the probe could not complete. This is not complete state validation, rollback or multiplayer. User-reported Windows runs matched at both 600/300 and 3600/1800 frames.

The next gate is an in-memory snapshot API and deterministic frame/input adapter inside a pinned Neo Geo source build, followed by canonical full-state comparison and two-client rollback. Keep licensed components and notices; never commit local game media, native translations, snapshots, hashes or logs.

## Native engine adaptation (AG-006)

The [Neo Geo frame/snapshot adapter](adapter/neogeo/README.md) builds on the pinned upstream source and creates a separate development tree. The user built the pinned overlay on Windows using MSYS2 UCRT64 and verified the 600/300 and 3600/1800 same-process replay probes (exit 0, 9,123,262 snapshot bytes). Two complete offline matches of the local test cartridge played successfully; exit 0. These diagnostics are partial. A startup watchdog reset at frame 9 and two bounded string truncation compiler warnings remain for investigation. The upstream executable remains unchanged.

## Desktop interface (AG-007)
 
The redesigned native Tk desktop application uses a distinct Arcade Games design: searchable library, title/filename filtering, favorites, recently played games, local settings and runtime diagnostics. No extra pip dependencies. Favorites and recent entries use local file paths and stay in the existing settings file. Recent entries are recorded after normal game-process exit (not a verification of completed matches). ZIP/NEO candidates are not full compatibility checks. The geometric title cards are original placeholders; no game artwork is distributed.

### Windows smoke test
Use the existing complete tested 0.19 portable runtime first. The separately compiled AG-006 binary has already passed the independent Windows tests, but packaging it with matching dependencies and translation tools for the new launcher is a separate step. Do not replace the working portable runtime. Run `python launcher.pyw` from the AG-007 folder, choose the known-good runtime and local cartridge folder in Settings if needed, search for a game, favorite it, launch offline, close normally, inspect Recently played and diagnostics, and restart to verify persistence. No online play, CPS2 backend, user profiles or game cover downloads are implemented yet.

## Integrated Neo Geo runtime (AG-008)

**Distribution requirement:** one self-contained Windows x64 ZIP, a single
ArcadeGames.exe entry point and both integrated engines (Neo Geo and CPS2).
End users must not separately download a runtime, Python, MSYS2 or compiler.
They supply their own lawful game media. This is a release acceptance
criterion, not a claim that today's development source ZIP is a finished
release. CPS2, the shared online system, packaging the frontend executable
and redistribution/license review are still pending.

AG-007: user verified 43 automated tests and successful offline launch/exit
with the redesigned Windows UI. AG-008 addresses the clipped settings Browse
control and stages the modified, already compiled AG-006 Neo Geo runtime.

### Developer staging on your Windows PC

Close Arcade Games and other runtime instances first. From a fresh checkout
of AG-008 in a short path, run the following **once**. Substitute your existing
trusted template directory and the patched source directory containing the
compiled build. The template must have been the matching complete 0.19
Windows portable distribution. No new runtime download is needed for this test.

```powershell
python -m unittest -v
python tools/stage_neogeo_runtime.py --template "C:\path\to\trusted-portable-runtime" --source "C:\path\to\patched-source"
python launcher.pyw
```

Staging verifies the exact edited AG-006 source digests and adapter files,
copies the two locally built executables, matching source translator/headers,
selected dependency files and existing license notices to a new temporary
directory, checks the engine version, AG-006 replay CLI guard and bundled
Python startup, then moves the checked runtime to `engines/neogeo/`.
The local marker records the executable's SHA-256; it is not a signature or
proof of reproducible build provenance. The stager assumes trusted inputs
and refuses an existing destination or output overlapping an input. It
never copies template user data, ROMs, saves, generated code or caches.
No upstream self-updater or optional shader plugin is carried forward in
this development bundle. The upstream runtime still handles rendering and
controller configuration; the in-game window has not yet been rebranded.

On startup and at launch, the frontend resolves the engine relative to its
own application directory, preferring the integrated build even if settings
contain an older external executable. A present but incomplete integrated
bundle is an error, not a silent fallback. External selection remains only
when no managed engine is present. All staged files are ignored by Git;
**do not upload the staged directory** or package its user cache. No release
binaries have been published by this change.

### Windows integration gate
1. Confirm staging exits successfully. Open Settings; it should say
   "Integrated — managed by Arcade Games", without a runtime Browse button.
   Choose your existing legal cartridge folder if needed.
2. Confirm `engines/neogeo/user` has no previous cartridge cache (the local
   startup check resets only its own newly staged probe data).
3. Launch an existing known-good cartridge from our UI; allow several minutes
   for local translation. The existing conservative fallback will retry an
   observed empty-cache failure once. If it fails, copy diagnostics and inspect
   the local log; do not delete a lock or copy the old cache.
4. Play a match, close normally, then launch again to test cache reuse.
5. Verify the old runtime was not modified. Test more supported titles before
   claiming broader compatibility.

Local automated tests exercise simulated staging/discovery and failures;
a real Windows build, DSP/video behavior, first translation and cache reuse
with the staged bundle must be validated on Windows. Even a successful
offline test does not establish rollback or multiplayer.

## Development

Run `python -m unittest -v` from this directory. Fixtures are synthetic. Windows smoke test: use a newly extracted test engine (not the known good installation), select a known working locally held cartridge, and click Play offline once. Keep all other engine windows closed. Wait for translation and automatic retry, play a match, exit and copy the diagnostic summary. Launch again to confirm cache reuse. Then restart and check paths persist.

Next: finish reliability and per-set compatibility tests; measure snapshot and frame execution costs, improve complete deterministic state coverage, test two local processes, then add universal rollback, private room codes and public lobbies. KOF '97 and Metal Slug X are initial test anchors, not catalog limits. An external executable alone cannot provide rollback.

## Credits

[vornoff/neogeo-launcher](https://github.com/vornoff/neogeo-launcher) is the external runtime (0.19, 34b670f). [tmcleroy/cps2recomp](https://github.com/tmcleroy/cps2recomp) is a networking design reference (2.6.0, 775948d). Neither project's code or artwork is bundled. Unofficial, not affiliated with SNK or either project. Keep ROMs and generated files outside this repository.
