#ifndef ARX_H
#define ARX_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define ARX_OK 0
#define ARX_ERR_TRUNCATED -1
#define ARX_ERR_MAGIC -2
#define ARX_ERR_VERSION -3
#define ARX_ERR_NOMEM -4

#define ARX_NAME_LEN 16

struct arx_entry {
    char name[ARX_NAME_LEN];
    uint32_t offset;
    uint32_t size;
};

struct arx_index {
    uint16_t version;
    uint16_t flags;
    uint32_t count;
    uint64_t file_size;
    struct arx_entry *entries;
};

/* Always call arx_free afterwards, also when parsing fails. */
int arx_parse(const uint8_t *data, size_t len, struct arx_index *idx);
void arx_free(struct arx_index *idx);
void arx_print(const struct arx_index *idx, FILE *out);

#endif
