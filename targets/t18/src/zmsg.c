#include "zmsg.h"

#include <stdlib.h>
#include <string.h>

#include "record.h"

/*
 * Name service message, numbers big endian:
 *   magic    "ZM"
 *   version  u8, 1
 *   flags    u8, bit 0: this is a reply
 *   id       u16
 *   counts   3 * u8, records in the answers, notes and extra sections
 *   spare    u8, 0
 *   records  of the three sections, one after the other
 * A message has at most 16384 bytes.
 */
#define ZM_SIZE_MAX 0x4000

static int read_header(struct zwire *w, struct zmsg *msg)
{
    const uint8_t *p;
    unsigned s;
    int rc = zwire_take(w, ZM_HEADER_SIZE, &p);

    if (rc != ZM_OK)
        return rc;
    if (memcmp(p, "ZM\x01", 3) != 0 || p[9] != 0)
        return ZM_ERR_HEADER;
    msg->flags = p[3];
    msg->id = (uint16_t)(p[4] << 8 | p[5]);
    for (s = 0; s < ZM_SECTIONS; s++)
        msg->sections[s].count = p[6 + s];
    return ZM_OK;
}

static int read_section(struct zwire *w, struct zsection *sec)
{
    unsigned i;
    int rc = ZM_OK;

    if (sec->count == 0)
        return ZM_OK;
    sec->recs = calloc(sec->count, sizeof(*sec->recs));
    if (!sec->recs)
        return ZM_ERR_NOMEM;
    for (i = 0; i < sec->count && rc == ZM_OK; i++)
        rc = zrec_read(w, &sec->recs[i]);
    return rc;
}

static void free_message(struct zmsg *msg)
{
    unsigned s, i;

    for (s = 0; s < ZM_SECTIONS; s++) {
        struct zsection *sec = &msg->sections[s];

        for (i = 0; sec->recs && i < sec->count; i++)
            zrec_clear(&sec->recs[i]);
        free(sec->recs);
    }
}

int zmsg_run(const uint8_t *data, size_t len, FILE *out)
{
    struct zwire w = {data, len, 0};
    struct zmsg msg;
    unsigned s;
    int rc;

    if (len > ZM_SIZE_MAX)
        return ZM_ERR_SIZE;
    memset(&msg, 0, sizeof(msg));
    rc = read_header(&w, &msg);
    for (s = 0; s < ZM_SECTIONS && rc == ZM_OK; s++)
        rc = read_section(&w, &msg.sections[s]);
    for (s = 0; s < ZM_SECTIONS && rc == ZM_OK; s++)
        rc = zmerge_section(&msg.sections[s]);
    if (rc == ZM_OK)
        zprint_message(&msg, out);
    free_message(&msg);
    return rc;
}
