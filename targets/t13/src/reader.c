#include "reader.h"

void reader_init(struct reader *r, const uint8_t *data, size_t len)
{
    r->data = data;
    r->len = len;
    r->pos = 0;
    r->failed = 0;
}

const uint8_t *reader_bytes(struct reader *r, size_t count)
{
    const uint8_t *at;

    if (r->failed || r->len - r->pos < count) {
        r->failed = 1;
        return NULL;
    }
    at = r->data + r->pos;
    r->pos += count;
    return at;
}

uint8_t reader_u8(struct reader *r)
{
    const uint8_t *at = reader_bytes(r, 1);

    return at ? at[0] : 0;
}

int16_t reader_i16(struct reader *r)
{
    const uint8_t *at = reader_bytes(r, 2);

    return at ? (int16_t)(at[0] | at[1] << 8) : 0;
}
