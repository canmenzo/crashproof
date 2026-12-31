#ifndef DATA_H
#define DATA_H

#include <stddef.h>
#include <stdint.h>

#define ZKEY_MAX 32

enum { ZT_ADDR = 0, ZT_WIDE = 1, ZT_PORT = 2, ZT_TEXT = 3, ZT_ALIAS = 4, ZT_KEY = 5, ZT_COUNT };

/* How the records of one type behave. */
struct ztype {
    const char *label;
    uint8_t width;  /* size of one item for types that hold a set of items, else 0 */
    uint8_t single; /* a name has one record of this type */
};

extern const struct ztype ztypes[ZT_COUNT];

/* The data of a record, in its own memory. */
struct zdata {
    uint8_t *bytes;
    uint16_t len;
};

/* Tells whether len bytes can be the data of a record of this type. */
int zdata_check(uint8_t type, const uint8_t *bytes, size_t len);

/* Sets the length of the data. The bytes that are there stay in place. */
int zdata_resize(struct zdata *d, uint16_t len);

#endif
