/* Arcade Games original diagnostic orchestration; no game code or assets. */
#include "ag_replay.h"
#include <stdlib.h>

ag_replay_status ag_replay_run(const ag_replay_api *api, unsigned frames,
                              unsigned checkpoint, ag_replay_report *report)
{
    if (!report) return AG_REPLAY_ERROR;
    *report = (ag_replay_report){0};
    if (!api || !api->frame || !api->step || !api->capture || !api->restore ||
        !api->release || frames > AG_MAX_FRAMES || !checkpoint ||
        checkpoint >= frames || api->frame(api->ctx) != 0)
        return AG_REPLAY_ERROR;
    ag_replay_status result = AG_REPLAY_ERROR;
    void *snapshot = NULL;
    ag_sample *baseline = calloc(frames - checkpoint, sizeof *baseline);
    if (!baseline) return result;
    for (unsigned f = 1; f <= frames; ++f) {
        ag_sample sample = {0};
        if (!api->step(api->ctx, &sample) || api->frame(api->ctx) != f) goto done;
        if (f == checkpoint) {
            snapshot = api->capture(api->ctx, &report->snapshot_bytes);
            if (!snapshot || !report->snapshot_bytes) goto done;
        }
        if (f > checkpoint) baseline[f - checkpoint - 1] = sample;
    }
    if (!api->restore(api->ctx, snapshot) || api->frame(api->ctx) != checkpoint)
        goto done;
    for (unsigned f = checkpoint + 1; f <= frames; ++f) {
        ag_sample sample = {0};
        if (!api->step(api->ctx, &sample) || api->frame(api->ctx) != f) goto done;
        unsigned mask = 0;
        for (unsigned i = 0; i < AG_TRACE_WORDS; ++i) {
            if (sample.words[i] != baseline[f - checkpoint - 1].words[i])
                mask |= 1u << i;
        }
        if (mask) {
            report->mismatch_frame = f;
            report->mismatch_mask = mask;
            result = AG_REPLAY_MISMATCH;
            goto done;
        }
    }
    result = AG_REPLAY_MATCH;
done:
    if (snapshot) api->release(api->ctx, snapshot);
    free(baseline);
    return result;
}
