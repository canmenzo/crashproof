#include "report.h"

#include <ctype.h>
#include <string.h>

#include "config.h"
#include "image.h"

static const char *const vendors[16] = {
    "generic", "arden", "bluefin", "corvid", "delta", "eastgate", "fenwick", "glasshouse",
    "harbor", "ironwood", "juniper", "kestrel", "lowland", "meridian", "northway", "orchard",
};

static const char *const kinds[8] = {
    "code", "data", "config", "font", "sound", "table", "patch", "other",
};

/* Builds "kind:name" for a section. */
static void section_label(char *label, const struct fw_section *sec, const char *name)
{
    char *p;

    strcpy(label, kinds[sec->kind & 7]);
    strcat(label, ":");
    strcat(label, name);
    for (p = label; *p; p++) {
        if (!isprint((unsigned char)*p))
            *p = '.';
    }
}

static void print_section(const struct fw_section *sec, const struct fw_extent *ext, const char *name,
                          const uint8_t *image, FILE *out)
{
    char label[FWPK_NAME_MAX + 8];

    section_label(label, sec, name);
    fprintf(out, "  %-20s at 0x%05lx  %lu bytes + %u  %s %lu  sum %08lx\n", label,
            (unsigned long)ext->base, (unsigned long)sec->size, ext->pad,
            sec->encoding == FWPK_RLE ? "rle" : "raw", (unsigned long)sec->stored,
            (unsigned long)image_sum(image + ext->base, sec->size));
    if ((sec->kind & 7) == FWPK_KIND_CONFIG)
        config_print(image + ext->base, sec->size, out);
}

void report_print(const struct fw_package *pkg, const struct fw_names *names,
                  const struct fw_layout *lay, const uint8_t *image, FILE *out)
{
    char label[FWPK_NAME_MAX + 8];
    unsigned i;
    int at;

    fprintf(out, "%s model %u revision %u\n", vendors[pkg->board >> 4], pkg->board & 15u, pkg->revision);
    fprintf(out, "%u sections, image %lu bytes\n", pkg->section_count, (unsigned long)lay->total);
    for (i = 0; i < pkg->section_count; i++)
        print_section(&pkg->sections[i], &lay->extents[i], names_get(names, &pkg->sections[i]), image, out);

    at = layout_find(lay, pkg, pkg->entry);
    if (at < 0) {
        fprintf(out, "entry 0x%05lx is not in a section\n", (unsigned long)pkg->entry);
        return;
    }
    section_label(label, &pkg->sections[at], names_get(names, &pkg->sections[at]));
    fprintf(out, "entry 0x%05lx in %s\n", (unsigned long)pkg->entry, label);
}
