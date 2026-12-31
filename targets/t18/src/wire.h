#ifndef WIRE_H
#define WIRE_H

#include <stddef.h>
#include <stdint.h>

/* A message and the read position in it. Numbers are big endian. */
struct zwire {
    const uint8_t *data;
    size_t len;
    size_t pos;
};

int zwire_u8(struct zwire *w, uint8_t *value);
int zwire_u16(struct zwire *w, uint16_t *value);

/* Steps over count bytes and points *bytes at the first of them. */
int zwire_take(struct zwire *w, size_t count, const uint8_t **bytes);

#endif
