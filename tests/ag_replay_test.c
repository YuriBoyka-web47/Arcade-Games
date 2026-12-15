#include "ag_replay.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct { uint64_t frame; uint32_t value; } machine;
typedef struct {
    machine state;
    unsigned captures, restores, releases;
    bool corrupt, fail_restore, fail_capture, bad_step, bad_frame;
} fixture;

static uint64_t frame(void *p) { return ((fixture *)p)->state.frame; }
static bool step(void *p, ag_sample *sample)
{
    fixture *f = p;
    if (f->bad_step && f->state.frame == 4) return false;
    f->state.frame += f->bad_frame ? 2 : 1;
    f->state.value = f->state.value * 33u + (uint32_t)f->state.frame;
    for (unsigned i = 0; i < AG_TRACE_WORDS; ++i)
        sample->words[i] = f->state.value + i;
    if (f->corrupt && f->restores) sample->words[4] ^= 1;
    return true;
}
static void *capture(void *p, size_t *bytes)
{
    fixture *f = p;
    ++f->captures;
    if (f->fail_capture) return NULL;
    machine *m = malloc(sizeof *m);
    if (!m) return NULL;
    *m = f->state;
    *bytes = sizeof *m;
    return m;
}
static bool restore(void *p, const void *m)
{
    fixture *f = p;
    ++f->restores;
    if (f->fail_restore) return false;
    f->state = *(const machine *)m;
    return true;
}
static void release(void *p, void *m) { ++((fixture *)p)->releases; free(m); }
static ag_replay_status test(fixture *f, unsigned total, unsigned boundary, ag_replay_report *r)
{
    ag_replay_api api = {f, frame, step, capture, restore, release};
    return ag_replay_run(&api, total, boundary, r);
}
int main(void)
{
    ag_replay_report r;
    fixture f = {0};
    assert(test(&f, 120, 60, &r) == AG_REPLAY_MATCH);
    assert(f.state.frame == 120 && f.captures == 1 && f.restores == 1 && f.releases == 1);
    assert(r.snapshot_bytes == sizeof(machine) && r.mismatch_frame == 0);
    f = (fixture){.corrupt=true};
    assert(test(&f, 120, 60, &r) == AG_REPLAY_MISMATCH);
    assert(r.mismatch_frame == 61 && r.mismatch_mask == (1u<<4) && f.releases == 1);
    f = (fixture){.fail_restore=true};
    assert(test(&f, 120, 60, &r) == AG_REPLAY_ERROR && f.releases == 1);
    f = (fixture){.fail_capture=true};
    assert(test(&f, 120, 60, &r) == AG_REPLAY_ERROR && f.releases == 0);
    f = (fixture){.bad_step=true};
    assert(test(&f, 10, 2, &r) == AG_REPLAY_ERROR && f.releases == 1);
    f = (fixture){.bad_frame=true};
    assert(test(&f, 10, 2, &r) == AG_REPLAY_ERROR && f.captures == 0);
    f = (fixture){0};
    assert(test(&f, 10, 10, &r) == AG_REPLAY_ERROR && f.captures == 0);
    assert(test(&f, AG_MAX_FRAMES+1, 10, &r) == AG_REPLAY_ERROR);
    assert(ag_replay_run(NULL, 10, 2, NULL) == AG_REPLAY_ERROR);
    puts("All 9 replay adapter cases passed.");
}
