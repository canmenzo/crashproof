#include "prog.h"

#include <stdlib.h>
#include <string.h>

#include "vmx.h"

/*
 * Program file, numbers little endian:
 *   magic      "VMX1"
 *   locals     u8, at most 32
 *   constants  u8
 *   code size  u16, not 0
 *   constants  one after the other, each a kind u8 and
 *                1 int   i32
 *                2 text  length u8, at most 40, and the characters
 *                3 list  count u8, 1 to 16, and count * i32
 *   code
 */
#define HEADER_SIZE 8

int32_t vmx_const_int(const struct vmx_const *c, unsigned i)
{
    const uint8_t *p = c->bytes + 4 * i;

    return (int32_t)(p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24);
}

static int load_const(struct vmx_const *c, const uint8_t *data, size_t len, size_t *pos)
{
    size_t size;

    if (len - *pos < 2)
        return VMX_ERR_TRUNCATED;
    c->kind = data[(*pos)++];
    if (c->kind == CONST_INT) {
        c->count = 1;
        size = 4;
    } else if (c->kind == CONST_TEXT) {
        c->count = data[(*pos)++];
        if (c->count > VMX_TEXT_MAX)
            return VMX_ERR_CONST;
        size = c->count;
    } else if (c->kind == CONST_LIST) {
        c->count = data[(*pos)++];
        if (c->count == 0 || c->count > VMX_LIST_MAX)
            return VMX_ERR_CONST;
        size = (size_t)c->count * 4;
    } else {
        return VMX_ERR_CONST;
    }
    if (len - *pos < size)
        return VMX_ERR_TRUNCATED;
    c->bytes = data + *pos;
    *pos += size;
    return VMX_OK;
}

int vmx_load(struct vmx_prog *prog, const uint8_t *data, size_t len)
{
    size_t pos = HEADER_SIZE;
    unsigned i;
    int rc;

    if (len < HEADER_SIZE)
        return VMX_ERR_TRUNCATED;
    if (memcmp(data, "VMX1", 4) != 0 || data[4] > VMX_LOCALS_MAX)
        return VMX_ERR_HEADER;
    prog->local_count = data[4];
    prog->const_count = data[5];
    prog->code_len = data[6] | (unsigned)data[7] << 8;
    if (prog->code_len == 0)
        return VMX_ERR_HEADER;

    if (prog->const_count) {
        prog->consts = calloc(prog->const_count, sizeof(*prog->consts));
        if (!prog->consts)
            return VMX_ERR_NOMEM;
    }
    for (i = 0; i < prog->const_count; i++) {
        rc = load_const(&prog->consts[i], data, len, &pos);
        if (rc != VMX_OK)
            return rc;
    }
    if (len - pos < prog->code_len)
        return VMX_ERR_TRUNCATED;
    prog->code = data + pos;
    return VMX_OK;
}
