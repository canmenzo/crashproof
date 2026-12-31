#ifndef SNAP_H
#define SNAP_H

#include <stdint.h>

#include "table.h"

#define SNAP_KEEP 4

/* The state of the table at one point of the journal. */
struct snap {
    unsigned record;
    unsigned entries;
    uint32_t bytes;
    uint32_t sum;
};

/* The most recent snapshots. */
struct snap_ring {
    struct snap snaps[SNAP_KEEP];
    unsigned taken;
};

void snap_take(struct snap_ring *ring, const struct table *t, unsigned record);

/* The snapshot that was taken as number n, counting from 0. */
const struct snap *snap_get(const struct snap_ring *ring, unsigned n);

#endif
