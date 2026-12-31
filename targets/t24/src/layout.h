#ifndef LAYOUT_H
#define LAYOUT_H

#include <stdint.h>

#include "package.h"

/* Where a section lives in the image. */
struct fw_extent {
    uint32_t base;
    uint32_t span; /* whole erase units */
    uint16_t pad;  /* unused bytes in the last unit */
};

struct fw_layout {
    struct fw_extent extents[FWPK_SECTIONS_MAX];
    uint32_t total;
};

/* Assigns every section its place in the image. */
void layout_build(struct fw_layout *lay, const struct fw_package *pkg);

/* Index of the section that contains an address, or -1. */
int layout_find(const struct fw_layout *lay, const struct fw_package *pkg, uint32_t address);

#endif
