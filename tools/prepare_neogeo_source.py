"""Create a separate patched copy of the reviewed Neo Geo Launcher 0.19 source."""
import argparse
import hashlib
from pathlib import Path
import shutil

PIN = "34b670f9562c480da9d6358b08142c53a9c2b6d7"
EXPECTED = {
    "CMakeLists.txt": "4d6b24c110b1e59d8b772f05f85c0777e16c373ebd9102784d87df8bef07502e",
    "src/main.c": "efc5fcee018324a700c2bf5012dc74667c5abd1ea9065f841f91fb37c783654f",
    "src/savestate.h": "8b93599e4c201ac7dd0c8dd9bbfa9e079d53ea444aaaff937a1c9711162070b5",
    "src/savestate.c": "4e0215e8f8a6bdfe1591d553859272d87f0d21a6d9a341a9437826d45828f380",
    "LICENSE": "fb2269e9e8586cacc2bc5db2bb660c721d0c36ff5768d17dac03afe7f4a248f4",
}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected source anchor. No in-place editing attempted.")
    return text.replace(old, new, 1)


HEADER = """/* Arcade Games: opaque, process-local diagnostic snapshots.
   Only use on the same initialized headless native cartridge session.
   Never serialize or accept these handles over the network. */
typedef struct ag_memory_snapshot ag_memory_snapshot;
ag_memory_snapshot *state_memory_capture(void);
size_t state_memory_size(const ag_memory_snapshot *snapshot);
bool state_memory_restore(const ag_memory_snapshot *snapshot);
void state_memory_free(ag_memory_snapshot *snapshot);
"""

MEMORY = r"""
/* Arcade Games: same-process snapshots; raw upstream stream retains host
   pointers and is intentionally NOT a canonical network state. */
#define AG_MEMORY_LIMIT ((size_t)128 * 1024 * 1024)
struct ag_memory_snapshot {
    uint8_t *bytes;
    size_t size;
    uint64_t epoch;
    uint32_t game_id;
};

static bool ag_memory_allowed(void)
{
    return s_framebuf && ng->sys == SYS_AES && ngl_mvs && ng->fixed_time &&
           !ng->save_dir[0] && recomp_active();
}

ag_memory_snapshot *state_memory_capture(void)
{
    if (!ag_memory_allowed()) { set_error("unsupported memory snapshot session"); return NULL; }
    ngstate_t s = { .saving = true, .limit = AG_MEMORY_LIMIT };
    machine_state(&s);
    if (s.err || !s.pos) { free(s.buf); set_error("memory snapshot capture failed"); return NULL; }
    ag_memory_snapshot *snap = malloc(sizeof *snap);
    if (!snap) { free(s.buf); set_error("out of memory"); return NULL; }
    *snap = (ag_memory_snapshot){s.buf, s.pos, s_memory_epoch, s_game_id};
    return snap;
}

size_t state_memory_size(const ag_memory_snapshot *snap) { return snap ? snap->size : 0; }
void state_memory_free(ag_memory_snapshot *snap)
{
    if (snap) { free(snap->bytes); free(snap); }
}

static bool ag_memory_apply(const ag_memory_snapshot *snap)
{
    ngstate_t s = { .buf = snap->bytes, .cap = snap->size };
    machine_state(&s);
    if (s.err || s.pos != s.cap) return false;
    adopt_run_mode(&s);
    return true;
}

bool state_memory_restore(const ag_memory_snapshot *snap)
{
    if (!ag_memory_allowed() || !snap || snap->epoch != s_memory_epoch ||
        snap->game_id != s_game_id || !snap->size || snap->size > AG_MEMORY_LIMIT) {
        set_error("incompatible memory snapshot"); return false;
    }
    /* Retain a local backup; if either restoration fails, stop the diagnostic.
       No claim that the machine can continue safely after a failed recovery. */
    ag_memory_snapshot *backup = state_memory_capture();
    if (!backup) return false;
    bool good = ag_memory_apply(snap);
    if (!good) {
        bool recovered = ag_memory_apply(backup);
        set_error(recovered ? "memory restore failed" : "memory restore and recovery failed");
    }
    state_memory_free(backup);
    return good;
}

"""

FRAME = r"""
/* Arcade Games: explicit board inputs at an emulated frame boundary.
   The diagnostic uses player-one scripted pulses; all other ports are zero.
   A future online adapter supplies inputs from both peers here. */
typedef struct {
    uint8_t players[4], status, coins;
} ag_frame_inputs;

static void ag_apply_inputs(const ag_frame_inputs *in)
{
    ng->in_p1 = in->players[0]; ng->in_p2 = in->players[1];
    ngl_in_p3 = in->players[2]; ngl_in_p4 = in->players[3];
    ng->in_status = in->status; ngl_in_coin = in->coins;
}

static uint64_t ag_frame_number(void *ctx) { (void)ctx; return ng->frame; }

static bool ag_frame_step(void *ctx, ag_sample *out)
{
    (void)ctx;
    ag_frame_inputs input = {0};
    for (int k = 0; k < npresses; ++k)
        if (ng->frame >= presses[k].frame && ng->frame - presses[k].frame < 6) {
            input.players[0] |= presses[k].p1;
            input.status |= presses[k].st;
            input.coins |= presses[k].coin;
        }
    ag_apply_inputs(&input);
    run_frame();
    out->words[0] = recomp_hash(ng->ram, 0x110000);
    out->words[1] = recomp_hash((uint8_t *)ng->vram, sizeof ng->vram);
    out->words[2] = recomp_hash(ng->z80ram, sizeof ng->z80ram);
    out->words[3] = recomp_hash((uint8_t *)framebuf, sizeof framebuf);
    int16_t pcm[4096 * 2];
    uint32_t hash = 2166136261u, frames = 0;
    int fetched;
    while ((fetched = sound_fetch(pcm, 4096)) > 0) {
        if (fetched > 4096 || frames + (unsigned)fetched > 65536) return false;
        frames += (unsigned)fetched;
        const uint8_t *bytes = (const uint8_t *)pcm;
        for (size_t i = 0; i < (size_t)fetched * 4; ++i) {
            hash ^= bytes[i]; hash *= 16777619u;
        }
    }
    out->words[4] = hash; out->words[5] = frames;
    return true;
}
static void *ag_capture(void *ctx, size_t *size)
{
    (void)ctx;
    ag_memory_snapshot *s = state_memory_capture();
    *size = state_memory_size(s);
    return s;
}
static bool ag_restore(void *ctx, const void *s)
{
    (void)ctx; return state_memory_restore(s);
}
static void ag_release(void *ctx, void *s) { (void)ctx; state_memory_free(s); }

static int ag_memory_replay(long frames, long checkpoint)
{
    if (frames <= 0 || frames > AG_MAX_FRAMES || checkpoint <= 0 || checkpoint >= frames ||
        ng->sys != SYS_AES || !ngl_mvs || ng->save_dir[0] || !recomp_active() ||
        getenv("NGL_RANDOM_INPUT") || getenv("NGL_POKE") || getenv("NGL_STATE_LOAD") ||
        getenv("NGL_STATE_SAVE") || getenv("NGL_HASHLOG") || getenv("NGL_LINELOG")) {
        fprintf(stderr, "AG replay requires --headless, a native MVS game, --no-card, "
                        "a valid checkpoint and no upstream test overrides\n");
        return 2;
    }
    ag_replay_api api = {NULL, ag_frame_number, ag_frame_step, ag_capture, ag_restore, ag_release};
    ag_replay_report report;
    ag_replay_status result = ag_replay_run(&api, (unsigned)frames, (unsigned)checkpoint, &report);
    if (result == AG_REPLAY_ERROR) {
        fprintf(stderr, "AG memory replay failed: %s\n", state_error());
        return 2;
    }
    printf("AG memory replay: frames=%ld checkpoint=%ld snapshot_bytes=%zu\n",
           frames, checkpoint, report.snapshot_bytes);
    if (result == AG_REPLAY_MISMATCH) {
        printf("AG memory replay: MISMATCH frame=%llu mask=%02x\n",
               (unsigned long long)report.mismatch_frame, report.mismatch_mask);
        return 1;
    }
    printf("AG memory replay: MATCH (partial RAM/video/audio diagnostics)\n");
    return 0;
}

"""


def transform(original):
    output = original.copy()
    s = original["src/savestate.h"]
    output["src/savestate.h"] = replace_once(s, "/* front end */", HEADER + "\n/* front end */")
    s = original["src/savestate.c"]
    s = replace_once(s, "size_t pos, cap;", "size_t pos, cap, limit;")
    s = replace_once(s, "static uint32_t s_game_id;", "static uint32_t s_game_id;\nstatic uint64_t s_memory_epoch;")
    s = replace_once(s, "    s_game_id = game_id;", "    s_game_id = game_id;\n    ++s_memory_epoch;")
    s = replace_once(s, "    if (s->err) return;\n    if (s->saving) {",
                     "    if (s->err) return;\n"
                     "    if (n > SIZE_MAX - s->pos || (s->limit && s->pos + n > s->limit)) "
                     "{ s->err = true; return; }\n    if (s->saving) {")
    s = replace_once(s, "            while (c < s->pos + n) c *= 2;",
                     "            while (c < s->pos + n) {\n"
                     "                if (c > SIZE_MAX / 2) { s->err = true; return; }\n"
                     "                c *= 2;\n            }\n"
                     "            if (s->limit && c > s->limit) c = s->limit;")
    output["src/savestate.c"] = replace_once(s, "static bool write_file(", MEMORY + "static bool write_file(")
    s = original["src/main.c"]
    s = replace_once(s, '#include "savestate.h"', '#include "savestate.h"\n#include "ag_replay.h"')
    s = replace_once(s, "int main(int argc, char **argv)", FRAME + "int main(int argc, char **argv)")
    s = replace_once(s, "    long headless = 0;", "    long headless = 0, ag_checkpoint = -1;")
    anchor = '        else if (!strcmp(argv[i], "--headless")'
    s = replace_once(s, anchor,
        '        else if (!strcmp(argv[i], "--ag-memory-replay-at")) {\n'
        '            if (i + 1 >= argc) return 2;\n'
        '            char *end; ag_checkpoint = strtol(argv[++i], &end, 10);\n'
        '            if (*end || ag_checkpoint <= 0) return 2;\n'
        '        }\n' + anchor)
    s = replace_once(s, "    if (!disc) {",
        "    if (ag_checkpoint >= 0 && (headless <= 0 || headless > AG_MAX_FRAMES ||\n"
        "        ag_checkpoint >= headless || mvs_cli != 1 || ng->save_dir[0] ||\n"
        "        auto_recomp || !recomp_lib || print_id || print_wait || print_dips ||\n"
        "        force_interp || profile_path || learn_dir || export_neo || extract_dir ||\n"
        "        extract_name || extract_cart || extract_z80 || list_files || verify)) {\n"
        "        fprintf(stderr, \"AG replay requires an explicit native library, headless MVS and no card\\n\");\n"
        "        return 2;\n"
        "    }\n"
        "    if (!disc) {")
    s = replace_once(s, "    if (headless) {\n        int16_t dump",
        "    if (ag_checkpoint >= 0) return ag_memory_replay(headless, ag_checkpoint);\n"
        "    if (headless) {\n        int16_t dump")
    output["src/main.c"] = s
    output["CMakeLists.txt"] = replace_once(original["CMakeLists.txt"],
        "src/recomp_rt.c src/savestate.c", "src/recomp_rt.c src/savestate.c src/ag_replay.c")
    return output


def prepare(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() or destination.is_relative_to(source):
        raise ValueError("Choose a new destination outside the original source directory")
    original = {}
    for name, expected in EXPECTED.items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Source file differs from reviewed commit: {name}")
        original[name] = data.decode("utf-8")
    edited = transform(original)
    # Only operate on a clean official source ZIP extraction, never a game or
    # an installed runtime directory. Exclude common generated/local folders.
    def ignore(folder, names):
        if Path(folder).resolve() != source:
            return []
        return set(names) & {".git", "user", "cache", "roms", "build", "dist", "__pycache__"}
    shutil.copytree(source, destination, ignore=ignore)
    for name, data in edited.items():
        if name != "LICENSE":
            (destination / name).write_bytes(data.encode("utf-8"))
    adapter = Path(__file__).resolve().parents[1] / "adapter" / "neogeo"
    for name in ("ag_replay.c", "ag_replay.h"):
        shutil.copyfile(adapter / name, destination / "src" / name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, help="Clean extracted pinned source ZIP")
    p.add_argument("--output", required=True, help="New non-existing developer source folder")
    args = p.parse_args()
    try:
        prepare(args.source, args.output)
    except (OSError, ValueError) as exc:
        p.exit(2, f"Preparation stopped: {exc}\n")
    print("Patched development source prepared. Original source preserved.")
    print("Build and test the new source before selecting it in the launcher.")


if __name__ == "__main__":
    main()
