#include "rsb.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

/*
 * String bundle script: "RSB1" followed by operations.
 *   0x01 DEFINE slot u8, length u8, text   store text in a slot
 *   0x02 SELECT slot u8                    make a slot the current string
 *   0x03 DELETE slot u8                    drop a slot
 *   0x04 EMIT                              print the current string
 *   0x05 UPPER  slot u8                    upper-case a slot in place
 *   0x00 END
 */
#define RSB_SLOTS 16

enum { OP_END = 0, OP_DEFINE = 1, OP_SELECT = 2, OP_DELETE = 3, OP_EMIT = 4, OP_UPPER = 5 };

struct rsb_state {
    char *slots[RSB_SLOTS];
    const char *current;
    unsigned emitted;
};

static void slot_clear(struct rsb_state *st, unsigned slot)
{
    if (st->current == st->slots[slot])
        st->current = NULL;
    free(st->slots[slot]);
    st->slots[slot] = NULL;
}

static int slot_define(struct rsb_state *st, unsigned slot, const uint8_t *text, uint8_t length)
{
    char *copy = malloc((size_t)length + 1);

    if (!copy)
        return RSB_ERR_NOMEM;
    memcpy(copy, text, length);
    copy[length] = '\0';
    slot_clear(st, slot);
    st->slots[slot] = copy;
    return RSB_OK;
}

static void emit(struct rsb_state *st, FILE *out)
{
    const char *p;

    if (!st->current) {
        fputs("(nothing selected)\n", out);
        return;
    }
    for (p = st->current; *p; p++)
        fputc(isprint((unsigned char)*p) ? *p : '?', out);
    fputc('\n', out);
    st->emitted++;
}

static int step(struct rsb_state *st, const uint8_t *data, size_t len, size_t *pos, FILE *out)
{
    uint8_t op = data[(*pos)++];
    unsigned slot = 0;
    char *p;

    if (op == OP_EMIT) {
        emit(st, out);
        return RSB_OK;
    }
    if (op < OP_DEFINE || op > OP_UPPER)
        return RSB_ERR_OPCODE;

    if (*pos >= len)
        return RSB_ERR_TRUNCATED;
    slot = data[(*pos)++];
    if (slot >= RSB_SLOTS)
        return RSB_ERR_SLOT;

    switch (op) {
    case OP_DEFINE: {
        uint8_t length;
        int rc;

        if (*pos >= len)
            return RSB_ERR_TRUNCATED;
        length = data[(*pos)++];
        if (len - *pos < length)
            return RSB_ERR_TRUNCATED;
        rc = slot_define(st, slot, data + *pos, length);
        *pos += length;
        return rc;
    }
    case OP_SELECT:
        if (!st->slots[slot])
            return RSB_ERR_SLOT;
        st->current = st->slots[slot];
        return RSB_OK;
    case OP_DELETE:
        slot_clear(st, slot);
        return RSB_OK;
    default: /* OP_UPPER */
        if (!st->slots[slot])
            return RSB_ERR_SLOT;
        for (p = st->slots[slot]; *p; p++)
            *p = (char)toupper((unsigned char)*p);
        return RSB_OK;
    }
}

int rsb_run(const uint8_t *data, size_t len, FILE *out)
{
    struct rsb_state st;
    size_t pos = 4;
    unsigned i, used = 0;
    int rc = RSB_OK;

    memset(&st, 0, sizeof(st));
    if (len < 4)
        return RSB_ERR_TRUNCATED;
    if (memcmp(data, "RSB1", 4) != 0)
        return RSB_ERR_MAGIC;

    while (rc == RSB_OK && pos < len && data[pos] != OP_END)
        rc = step(&st, data, len, &pos, out);

    for (i = 0; i < RSB_SLOTS; i++) {
        if (st.slots[i])
            used++;
        free(st.slots[i]);
    }
    if (rc == RSB_OK)
        fprintf(out, "%u emitted, %u slots in use\n", st.emitted, used);
    return rc;
}
