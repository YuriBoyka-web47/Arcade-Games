#ifndef AG_REPLAY_H
#define AG_REPLAY_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { AG_TRACE_WORDS = 6, AG_MAX_FRAMES = 20000 };
/* CPU RAM, VRAM, Z80 RAM, framebuffer, PCM fingerprint, PCM frame count.
   Diagnostic only; not a complete or collision-resistant state digest. */
typedef struct { uint32_t words[AG_TRACE_WORDS]; } ag_sample;
typedef struct {
    void *ctx;
    uint64_t (*frame)(void *);
    bool (*step)(void *, ag_sample *);
    void *(*capture)(void *, size_t *);
    bool (*restore)(void *, const void *);
    void (*release)(void *, void *);
} ag_replay_api;
typedef enum { AG_REPLAY_ERROR = 0, AG_REPLAY_MATCH, AG_REPLAY_MISMATCH } ag_replay_status;
typedef struct {
    size_t snapshot_bytes;
    uint64_t mismatch_frame;
    unsigned mismatch_mask;
} ag_replay_report;
/* An initialized frame-zero machine, same-process trusted snapshots only.
   Leaves the machine at the replay boundary (or failed step on error). */
ag_replay_status ag_replay_run(const ag_replay_api *, unsigned frames,
                              unsigned checkpoint, ag_replay_report *);
#endif
