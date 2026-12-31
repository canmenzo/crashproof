#include "table.h"

#include <stdlib.h>
#include <string.h>

void table_init(struct table *t)
{
    memset(t, 0, sizeof(*t));
}

void table_free(struct table *t)
{
    while (t->used > 0)
        table_drop(t, t->slots[t->used - 1]);
    free(t->slots);
}

static int same_key(const struct entry *e, const uint8_t *key, size_t key_len)
{
    return e->key_len == key_len && memcmp(e->key, key, key_len) == 0;
}

static void set_key(struct entry *e, const uint8_t *key, size_t key_len)
{
    memcpy(e->key, key, key_len);
    e->key_len = (uint8_t)key_len;
}

struct entry *table_find(struct table *t, const uint8_t *key, size_t key_len)
{
    size_t i;

    if (t->recent && same_key(t->recent, key, key_len))
        return t->recent;
    for (i = 0; i < t->used; i++) {
        if (same_key(t->slots[i], key, key_len)) {
            t->recent = t->slots[i];
            return t->recent;
        }
    }
    return NULL;
}

struct entry *table_add(struct table *t, const uint8_t *key, size_t key_len)
{
    struct entry *e;

    if (t->used == t->size) {
        size_t size = t->size ? t->size * 2 : 8;
        struct entry **slots = realloc(t->slots, size * sizeof(*slots));

        if (!slots)
            return NULL;
        t->slots = slots;
        t->size = size;
    }
    e = calloc(1, sizeof(*e));
    if (!e)
        return NULL;
    set_key(e, key, key_len);
    e->slot = t->used;
    t->slots[t->used++] = e;
    return e;
}

void table_drop(struct table *t, struct entry *e)
{
    struct entry *last = t->slots[--t->used];

    last->slot = e->slot;
    t->slots[e->slot] = last;
    if (t->recent == e)
        t->recent = NULL;
    free(e->value);
    free(e);
}

void table_rename(struct table *t, struct entry *e, const uint8_t *key, size_t key_len)
{
    struct entry *old = table_find(t, key, key_len);

    if (old == e)
        return;
    if (old)
        table_drop(t, old);
    set_key(e, key, key_len);
}
