#include "name.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

#include "record.h"
#include "zmsg.h"

/*
 * A name is a run of labels:
 *   0x01..0x3f  a label of that many characters follows
 *   0x00        end of the name
 *   0xc0..0xff  with the next byte, a 14 bit offset: the name goes on at that earlier place in the message
 */
#define LABEL_MAX 0x3f
#define LABEL_BACK 0xc0

static size_t back_offset(const uint8_t *p)
{
    return (size_t)(p[0] & 0x3f) << 8 | p[1];
}

static int label_ok(const uint8_t *p, size_t len)
{
    size_t i;

    for (i = 0; i < len; i++)
        if (!isalnum(p[i]) && p[i] != '-' && p[i] != '_')
            return 0;
    return 1;
}

int zname_skip(struct zwire *w)
{
    struct zwire at = *w;
    size_t run = w->pos;
    size_t total = 0;
    int moved = 0;

    for (;;) {
        const uint8_t *p;
        uint8_t len;
        int rc = zwire_u8(&at, &len);

        if (rc != ZM_OK)
            return rc;
        if (len >= LABEL_BACK) {
            rc = zwire_take(&at, 1, &p);
            if (rc != ZM_OK)
                return rc;
            if (!moved)
                w->pos = at.pos;
            moved = 1;
            at.pos = back_offset(p - 1);
            if (at.pos < ZM_HEADER_SIZE || at.pos >= run)
                return ZM_ERR_NAME;
            run = at.pos;
            continue;
        }
        if (len > LABEL_MAX)
            return ZM_ERR_NAME;
        if (len == 0)
            break;
        rc = zwire_take(&at, len, &p);
        if (rc != ZM_OK)
            return rc;
        total += (size_t)len + 1;
        if (total > ZNAME_MAX || !label_ok(p, len))
            return ZM_ERR_NAME;
    }
    if (!moved)
        w->pos = at.pos;
    return ZM_OK;
}

char *zname_text(const struct zwire *w, size_t pos)
{
    char text[ZNAME_MAX + 1];
    const uint8_t *p = w->data + pos;
    size_t n = 0;
    char *copy;

    while (*p) {
        if (*p >= LABEL_BACK) {
            p = w->data + back_offset(p);
            continue;
        }
        memcpy(text + n, p + 1, *p);
        n += *p;
        text[n++] = '.';
        p += *p + 1;
    }
    if (n == 0)
        text[n++] = '.';
    copy = malloc(n + 1);
    if (copy) {
        memcpy(copy, text, n);
        copy[n] = '\0';
    }
    return copy;
}

int zname_equal(const char *a, const char *b)
{
    while (*a && tolower((unsigned char)*a) == tolower((unsigned char)*b)) {
        a++;
        b++;
    }
    return *a == *b;
}
