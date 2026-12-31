#include "image.h"

#include <stdlib.h>
#include <string.h>

#include "fwpk.h"
#include "unpack.h"

int image_load(uint8_t **image, const struct fw_package *pkg, const struct fw_layout *lay)
{
    uint8_t *mem = malloc(lay->total ? lay->total : 1);
    unsigned i;
    int rc = FWPK_OK;

    if (!mem)
        return FWPK_ERR_NOMEM;
    memset(mem, 0xff, lay->total);

    for (i = 0; rc == FWPK_OK && i < pkg->section_count; i++) {
        const struct fw_section *sec = &pkg->sections[i];

        rc = unpack_section(sec, pkg->data + sec->offset, mem + lay->extents[i].base);
    }
    if (rc != FWPK_OK) {
        free(mem);
        return rc;
    }
    *image = mem;
    return FWPK_OK;
}

uint32_t image_sum(const uint8_t *p, uint32_t size)
{
    uint32_t a = 1, b = 0;

    while (size--) {
        a = (a + *p++) % 65521;
        b = (b + a) % 65521;
    }
    return b << 16 | a;
}
