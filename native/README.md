# Arcade Games native engine — AG-004 foundation

Independent C++17 source, no NeoGeo Launcher or CPS2Recomp dependency. The existing
Python launcher remains on its tested external-engine path; this native executable
is a separate development target. **This is not yet a playable arcade emulator.**

## What works now

- System-agnostic core interface: reset, rational frame timing, frame stepping,
  up to four independent input ports, save/restore and state fingerprints.
- Catalog and explicit availability checks for the planned Neo Geo MVS/AES and
  Capcom CPS-1/2/3 cores. Unimplemented cores are never substituted silently.
- Original ROM-free synthetic diagnostic board for deterministic tests.
- Versioned canonical little-endian snapshots, including every mutable diagnostic
  field; incompatible or malformed states are rejected transactionally.
- Local late-input correction test: save at frame 20, simulate incorrect input,
  restore, replay correct inputs and compare with an uninterrupted reference.
  This proves the contract on the synthetic board only, not real hardware or
  actual network play.

## Build and run (Windows with a C++17 compiler and CMake)

From the repository root, in a developer PowerShell with CMake and a supported
C++ compiler installed:

```powershell
cmake -S native -B native/build
cmake --build native/build --config Release
ctest --test-dir native/build -C Release --output-on-failure
```

With the Visual Studio generator:

```powershell
.\native\build\Release\arcade-engine.exe --list-cores
.\native\build\Release\arcade-engine.exe --diagnostic
```

Single-configuration generators place executables directly in the build folder.
The diagnostic must report 120 frames and fingerprint `f4f2b2446c3c0243`.
No game or BIOS files are required.

On Linux with GCC or Clang, no build generator is necessary:

```sh
mkdir -p native/build
c++ -std=c++17 -Wall -Wextra -Wpedantic -I native/include native/src/core.cpp native/src/main.cpp -o native/build/arcade-engine
c++ -std=c++17 -Wall -Wextra -Wpedantic -I native/include native/src/core.cpp native/tests/core_tests.cpp -o native/build/arcade-core-tests
native/build/arcade-engine --diagnostic
native/build/arcade-core-tests
```

## Architecture and next implementation gates

1. Define a bounded memory bus and independent CPU execution contract; begin
   a 68000 instruction implementation against public architecture documentation
   and original synthetic programs. Exceptions, addressing, timing and interrupts
   must be tested; do not claim full CPU compatibility early.
2. Add a Neo Geo machine core with board memory mapping, timing, graphics,
   audio, controllers and a loader for legally held user media. Add real
   hardware regression tests. Preserve all machine state, including timing
   remainders, audio, interrupts and memory; use per-core snapshot schemas and
   content/build identity checks before accepting real-game snapshots.
3. Expose the machine core through an independent runtime/frontend boundary.
   Add video/audio output and input mapping. Replace the external executable
   only after the new core passes boot, gameplay, stability and state tests.
4. Add bounded frame history, input prediction, rollback/resimulation,
   desynchronization detection and deterministic two-process tests; then
   transport, private rooms and public lobbies. Do not treat the diagnostic
   fingerprint as authentication, collision-proof identity or a network protocol.
5. Add CPS-1 and CPS-2 machine cores using the same host interface and shared
   CPU components where appropriate. CPS-3 is a later expansion. Verify each
   supported title's offline and applicable versus/cooperative multiplayer
   modes. No single-game patches are assumed to guarantee a full catalog.

The public interface is internal C++ source, not a frozen binary/plugin ABI.
Use original implementations and independently sourced hardware specifications;
review licenses before integrating any external code. No ROMs, BIOS data,
translated game code, commercial game assets or generated game files belong in
this repository.
