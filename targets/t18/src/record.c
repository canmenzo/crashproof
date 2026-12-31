#include "record.h"

#include <stdlib.h>
#include <string.h>

#include "name.h"
#include "zmsg.h"

/*
 * Record:
 *   name     owner name
 *   type     u8
 *   flags    u8, bit 0: withdraw, takes the listed items away from the earlier records of that name and type
 *   ttl      u16, seconds
 *   size     u16, bytes of data
 *   data
 */

static int read_alias(struct zwire *w, struct zrec *rec, uint16_t size)
{
    size_t start = w->pos;
    int rc = zname_skip(w);

    if (rc != ZM_OK)
        return rc;
    if (w->pos != start + size)
        return ZM_ERR_DATA;
    rec->data.bytes = (uint8_t *)zname_text(w, start);
    if (!rec->data.bytes)
        return ZM_ERR_NOMEM;
    rec->data.len = (uint16_t)(strlen((char *)rec->data.bytes) + 1);
    return ZM_OK;
}

static int read_data(struct zwire *w, struct zrec *rec, uint16_t size)
{
    const uint8_t *bytes;
    int rc = zwire_take(w, size, &bytes);

    if (rc == ZM_OK)
        rc = zdata_check(rec->type, bytes, size);
    if (rc == ZM_OK)
        rc = zdata_resize(&rec->data, size);
    if (rc == ZM_OK)
        memcpy(rec->data.bytes, bytes, size);
    return rc;
}

int zrec_read(struct zwire *w, struct zrec *rec)
{
    size_t start = w->pos;
    uint16_t size = 0;
    int rc = zname_skip(w);

    if (rc != ZM_OK)
        return rc;
    rec->name = zname_text(w, start);
    if (!rec->name)
        return ZM_ERR_NOMEM;

    if ((rc = zwire_u8(w, &rec->type)) != ZM_OK || (rc = zwire_u8(w, &rec->flags)) != ZM_OK ||
        (rc = zwire_u16(w, &rec->ttl)) != ZM_OK || (rc = zwire_u16(w, &size)) != ZM_OK)
        return rc;
    if (rec->type >= ZT_COUNT)
        return ZM_ERR_TYPE;
    if ((rec->flags & ZR_WITHDRAW) && !ztypes[rec->type].width)
        return ZM_ERR_TYPE;
    return rec->type == ZT_ALIAS ? read_alias(w, rec, size) : read_data(w, rec, size);
}

void zrec_clear(struct zrec *rec)
{
    free(rec->name);
    free(rec->data.bytes);
    memset(rec, 0, sizeof(*rec));
}
