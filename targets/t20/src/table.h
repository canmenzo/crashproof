#ifndef TABLE_H
#define TABLE_H

#include <stddef.h>
#include <stdint.h>

#include "record.h"

struct entry {
    uint8_t key[RLOG_KEY_MAX];
    uint8_t key_len;
    uint8_t changed; /* since the last commit */
    uint16_t label;  /* leading bytes of the value that are its label */
    uint32_t length;
    uint8_t *value;
    uint32_t commit; /* number of the commit that last covered the entry */
    size_t slot;
};

struct table {
    struct entry **slots;
    size_t used;
    size_t size;
    struct entry *recent; /* result of the last successful lookup */
};

void table_init(struct table *t);
void table_free(struct table *t);

/* The entry stored under a key, or NULL. */
struct entry *table_find(struct table *t, const uint8_t *key, size_t key_len);

/* Adds an entry with an empty value under a new key. */
struct entry *table_add(struct table *t, const uint8_t *key, size_t key_len);

/* Removes an entry and releases it. */
void table_drop(struct table *t, struct entry *e);

/* Moves an entry to another key and replaces the entry stored under it. */
void table_rename(struct table *t, struct entry *e, const uint8_t *key, size_t key_len);

#endif
