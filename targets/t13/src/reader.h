#ifndef READER_H
#define READER_H

#include <stddef.h>
#include <stdint.h>

/* Forward reader over the file. After a short read it stays failed and returns zeros. */
struct reader {
    const uint8_t *data;
    size_t len;
    size_t pos;
    int failed;
};

void reader_init(struct reader *r, const uint8_t *data, size_t len);
const uint8_t *reader_bytes(struct reader *r, size_t count);
uint8_t reader_u8(struct reader *r);
int16_t reader_i16(struct reader *r);

#endif
