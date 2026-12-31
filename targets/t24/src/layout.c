#include "layout.h"

static uint32_t round_up(uint32_t size, unsigned unit)
{
    uint32_t mask = (1u << unit) - 1;

    return (size + mask) & ~mask;
}

void layout_build(struct fw_layout *lay, const struct fw_package *pkg)
{
    unsigned i;

    lay->total = 0;
    for (i = 0; i < pkg->section_count; i++) {
        const struct fw_section *sec = &pkg->sections[i];
        struct fw_extent *ext = &lay->extents[i];

        ext->base = lay->total;
        ext->span = round_up(sec->size, sec->unit);
        ext->pad = ext->span - sec->size;
        lay->total += ext->span;
    }
}

int layout_find(const struct fw_layout *lay, const struct fw_package *pkg, uint32_t address)
{
    unsigned i;

    for (i = 0; i < pkg->section_count; i++) {
        if (address >= lay->extents[i].base && address - lay->extents[i].base < pkg->sections[i].size)
            return (int)i;
    }
    return -1;
}
