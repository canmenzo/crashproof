#include "data.h"

#include <stdlib.h>

#include "zmsg.h"

/*
 * Data by type:
 *   0 ADDR   items of 4 bytes, a host address each
 *   1 WIDE   items of 16 bytes, a long host address each
 *   2 PORT   items of 3 bytes: protocol u8, port u16
 *   3 TEXT   strings, each a length u8 and that many characters
 *   4 ALIAS  one name
 *   5 KEY    up to 32 bytes
 * A record carries at least one byte.
 */
const struct ztype ztypes[ZT_COUNT] = {
    [ZT_ADDR] = {"ADDR", 4, 0},
    [ZT_WIDE] = {"WIDE", 16, 0},
    [ZT_PORT] = {"PORT", 3, 0},
    [ZT_TEXT] = {"TEXT", 0, 0},
    [ZT_ALIAS] = {"ALIAS", 0, 1},
    [ZT_KEY] = {"KEY", 0, 1},
};

int zdata_check(uint8_t type, const uint8_t *bytes, size_t len)
{
    size_t pos = 0;

    if (len == 0)
        return ZM_ERR_DATA;
    if (ztypes[type].width)
        return len % ztypes[type].width ? ZM_ERR_DATA : ZM_OK;
    if (type == ZT_KEY)
        return len > ZKEY_MAX ? ZM_ERR_DATA : ZM_OK;
    if (type == ZT_TEXT) {
        while (pos < len)
            pos += (size_t)bytes[pos] + 1;
        return pos == len ? ZM_OK : ZM_ERR_DATA;
    }
    return ZM_OK;
}

int zdata_resize(struct zdata *d, uint16_t len)
{
    uint8_t *bytes;

    if (len == 0) {
        free(d->bytes);
        d->bytes = NULL;
        d->len = 0;
        return ZM_OK;
    }
    bytes = realloc(d->bytes, len);
    if (!bytes)
        return ZM_ERR_NOMEM;
    d->bytes = bytes;
    d->len = len;
    return ZM_OK;
}
