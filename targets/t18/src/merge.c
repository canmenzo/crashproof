#include "record.h"

#include <string.h>

#include "name.h"
#include "zmsg.h"

static struct zrec *find(struct zrec *recs, unsigned count, const struct zrec *like)
{
    unsigned i;

    for (i = 0; i < count; i++)
        if (recs[i].type == like->type && zname_equal(recs[i].name, like->name))
            return &recs[i];
    return NULL;
}

static int holds(const uint8_t *items, size_t len, const uint8_t *item, size_t width)
{
    size_t i;

    for (i = 0; i < len; i += width)
        if (memcmp(items + i, item, width) == 0)
            return 1;
    return 0;
}

static int same_data(const struct zdata *a, const struct zdata *b)
{
    return a->len == b->len && memcmp(a->bytes, b->bytes, a->len) == 0;
}

/* Adds the strings of more after those of keep. */
static int append(struct zdata *keep, const struct zdata *more)
{
    uint16_t len = keep->len;
    int rc = zdata_resize(keep, len + more->len);

    if (rc == ZM_OK)
        memcpy(keep->bytes + len, more->bytes, more->len);
    return rc;
}

/* Adds the items of more that keep does not have yet. */
static int join(struct zdata *keep, const struct zdata *more, size_t width)
{
    uint16_t len = keep->len;
    size_t i;
    int rc = zdata_resize(keep, len + more->len);

    if (rc != ZM_OK)
        return rc;
    for (i = 0; i < more->len; i += width) {
        if (holds(keep->bytes, len, more->bytes + i, width))
            continue;
        memcpy(keep->bytes + len, more->bytes + i, width);
        len += width;
    }
    return zdata_resize(keep, len);
}

/* Takes the items of gone out of keep. The others close ranks and keep their order. */
static int withdraw(struct zdata *keep, const struct zdata *gone, size_t width)
{
    uint16_t len = 0;
    size_t i;

    for (i = 0; i < keep->len; i += width) {
        if (holds(gone->bytes, gone->len, keep->bytes + i, width))
            continue;
        memmove(keep->bytes + len, keep->bytes + i, width);
        len += width;
    }
    return zdata_resize(keep, len);
}

static int fold(struct zrec *keep, const struct zrec *rec)
{
    const struct ztype *type = &ztypes[rec->type];

    if (rec->flags & ZR_WITHDRAW)
        return withdraw(&keep->data, &rec->data, type->width);
    if (rec->ttl < keep->ttl)
        keep->ttl = rec->ttl;
    if (type->single)
        return same_data(&keep->data, &rec->data) ? ZM_OK : ZM_ERR_CONFLICT;
    if (type->width)
        return join(&keep->data, &rec->data, type->width);
    return append(&keep->data, &rec->data);
}

int zmerge_section(struct zsection *sec)
{
    unsigned i, kept = 0;
    int rc = ZM_OK;

    for (i = 0; i < sec->count && rc == ZM_OK; i++) {
        struct zrec *rec = &sec->recs[i];
        struct zrec *keep = find(sec->recs, kept, rec);

        if (keep)
            rc = fold(keep, rec);
        if (keep || (rec->flags & ZR_WITHDRAW)) {
            zrec_clear(rec);
            continue;
        }
        if (kept != i) {
            sec->recs[kept] = *rec;
            memset(rec, 0, sizeof(*rec));
        }
        kept++;
    }
    if (rc == ZM_OK)
        sec->count = kept;
    return rc;
}
