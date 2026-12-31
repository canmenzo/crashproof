#include "snap.h"

static uint32_t sum_bytes(uint32_t sum, const uint8_t *p, uint32_t n)
{
    while (n--)
        sum = (sum ^ *p++) * 16777619u;
    return sum;
}

void snap_take(struct snap_ring *ring, const struct table *t, unsigned record)
{
    struct snap *s = &ring->snaps[ring->taken++ % SNAP_KEEP];
    size_t i;

    s->record = record;
    s->entries = (unsigned)t->used;
    s->bytes = 0;
    s->sum = 2166136261u;
    for (i = 0; i < t->used; i++) {
        const struct entry *e = t->slots[i];

        s->bytes += e->length;
        s->sum = sum_bytes(s->sum, e->key, e->key_len);
        s->sum = sum_bytes(s->sum, e->value, e->length);
    }
}

const struct snap *snap_get(const struct snap_ring *ring, unsigned n)
{
    return &ring->snaps[n % SNAP_KEEP];
}
