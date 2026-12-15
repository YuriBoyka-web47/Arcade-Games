# AG-006: first native frame/snapshot adapter (development only)

This uses the existing Neo Geo Launcher source and its serializer, not a newly
written emulator. Source target: vornoff/neogeo-launcher commit
`34b670f9562c480da9d6358b08142c53a9c2b6d7`, VERSION 0.19. The source archive
has an MIT license; all upstream third-party notices must remain intact.

[Exact upstream source ZIP](https://github.com/vornoff/neogeo-launcher/archive/34b670f9562c480da9d6358b08142c53a9c2b6d7.zip)

`tools/prepare_neogeo_source.py` checks the exact edited-file and license
SHA-256 values, copies the clean extracted source to a distinct new directory,
and adds an original C replay driver and a narrow source overlay. Never point
it at a game directory or the existing portable release installation.
No BIOS, ROM, generated game code, binaries or user data are checked into this
repository. The upstream project remains separately attributed.

## What was added

- Explicit four-port raw input application at a frame boundary; diagnostic
  input uses only the existing player-one script, with other ports zero.
- An opaque same-process, same-session in-memory snapshot using the existing
  machine serializer and restore hooks. Capture limited to 128 MiB per
  snapshot. A failed restore attempts local recovery and **stops the test**;
  this is not a production rollback ring.
- A bounded local replay driver: capture at checkpoint, run to end, restore,
  replay, and compare CPU RAM range, VRAM, Z80 RAM, framebuffer fingerprints,
  PCM fingerprint and PCM frame count. This is a partial diagnostic, not
  canonical full machine state or cross-machine determinism.
- New CLI `--ag-memory-replay-at N`, available **only in a newly compiled
  patched engine**. Requires explicit native library, headless MVS,
  `--no-card`, `--no-auto-recomp` and no upstream test overrides.
  Original windowed and normal headless execution paths are retained.

## Prepare the source

Download/extract the exact source ZIP, then from the Arcade Games project root:

```powershell
python tools/prepare_neogeo_source.py --source "D:\Code\neogeo-launcher-34b670f9562c480da9d6358b08142c53a9c2b6d7" --output "D:\Code\ArcadeNeoGeo-Dev"
```

If Windows extracted a nested directory, select the one with CMakeLists.txt.
The output must not already exist. This does **not** build an executable.

## Build and test gates

The upstream CMake project requires C/C++, Python, pkg-config, SDL2 and OpenGL;
its packaged Windows release uses MinGW. Follow the upstream build setup and
verify the patched build before putting its executable in a **separate**
portable test bundle. Do not overwrite the stable launcher, or substitute a
different generated-library ABI. A complete Windows build still needs testing.

Once built and placed in a matching separate bundle, the local diagnostic
can be invoked with redirected stdout/stderr and the same prepared cartridge
and compatible native library, e.g. using flags:

```text
neogeo-launcher.exe <local cartridge> --mvs --free-play 1 --region us --no-card --no-auto-recomp --recomp <local game.so> --headless 600 --ag-memory-replay-at 300 --press 120:o --press 180:s --press 240:a
```

Clear inherited NGL_* test variables first, use the matching bundle's native
library, and close all other instances. Run only after the source build is
verified. Expected outcome: MATCH or a specific mismatching frame and bitmask
(bits 0–5 correspond to CPU RAM, VRAM, Z80 RAM, framebuffer, PCM fingerprint
and PCM frame count). The mode writes no card/backup or snapshot file.

The existing save format serializes raw structures and deliberately preserves
some host fields on restore. Same-process opaque snapshots must not be sent
over the network, persisted as a file, compared as canonical hashes, or accepted
from another process. Persistent card state, complete input/state coverage,
scheduler and audio presentation, performance, full canonical digests, two
clients and actual network rollback still need work.

## Local tests

```sh
gcc -std=c11 -Wall -Wextra -Wpedantic -Werror -I adapter/neogeo adapter/neogeo/ag_replay.c tests/ag_replay_test.c -o ag-replay-test
./ag-replay-test
python -m unittest -v
```

The C test covers synthetic frame/replay success, mismatch, invalid boundaries,
frame counter and failure cleanup. Source copy/patch is checked independently;
the entire engine is not yet built or exercised by these tests.
