#include "pack.h"

void cursor_init(struct cursor *c, const uint8_t *data, size_t len)
{
    c->at = data;
    c->end = data + len;
    c->failed = 0;
}

const uint8_t *cursor_bytes(struct cursor *c, size_t count)
{
    const uint8_t *at = c->at;

    if (c->failed || (size_t)(c->end - at) < count) {
        c->failed = 1;
        return NULL;
    }
    c->at += count;
    return at;
}

uint8_t cursor_u8(struct cursor *c)
{
    const uint8_t *at = cursor_bytes(c, 1);

    return at ? at[0] : 0;
}

uint16_t cursor_u16(struct cursor *c)
{
    const uint8_t *at = cursor_bytes(c, 2);

    return at ? (uint16_t)(at[0] | at[1] << 8) : 0;
}
