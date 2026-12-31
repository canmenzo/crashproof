#include "wire.h"

#include "zmsg.h"

int zwire_take(struct zwire *w, size_t count, const uint8_t **bytes)
{
    if (w->len - w->pos < count)
        return ZM_ERR_TRUNCATED;
    *bytes = w->data + w->pos;
    w->pos += count;
    return ZM_OK;
}

int zwire_u8(struct zwire *w, uint8_t *value)
{
    const uint8_t *p;
    int rc = zwire_take(w, 1, &p);

    if (rc == ZM_OK)
        *value = p[0];
    return rc;
}

int zwire_u16(struct zwire *w, uint16_t *value)
{
    const uint8_t *p;
    int rc = zwire_take(w, 2, &p);

    if (rc == ZM_OK)
        *value = (uint16_t)(p[0] << 8 | p[1]);
    return rc;
}
