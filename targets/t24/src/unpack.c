#include "unpack.h"

#include <string.h>

#include "fwpk.h"

/*
 * Run-length stream: a control byte, then its operand.
 *   0x00..0x7f   control + 1 literal bytes follow
 *   0x80..0xff   one byte follows, repeated (control & 0x7f) + 1 times
 */
static int unpack_rle(const uint8_t *src, uint32_t stored, uint8_t *dst, uint32_t size)
{
    uint32_t in = 0, out = 0, n;
    uint8_t control;

    while (out < size) {
        if (stored - in < 2)
            return FWPK_ERR_STREAM;
        control = src[in++];
        n = (control & 0x7fu) + 1;
        if (n > size - out)
            return FWPK_ERR_STREAM;
        if (control & 0x80) {
            memset(dst + out, src[in++], n);
        } else {
            if (n > stored - in)
                return FWPK_ERR_STREAM;
            memcpy(dst + out, src + in, n);
            in += n;
        }
        out += n;
    }
    return in == stored ? FWPK_OK : FWPK_ERR_STREAM;
}

static int unpack_raw(const uint8_t *src, uint8_t *dst, uint32_t size)
{
    memcpy(dst, src, size);
    return FWPK_OK;
}

int unpack_section(const struct fw_section *sec, const uint8_t *src, uint8_t *dst)
{
    if (sec->encoding == FWPK_RLE)
        return unpack_rle(src, sec->stored, dst, sec->size);
    return unpack_raw(src, dst, sec->size);
}
