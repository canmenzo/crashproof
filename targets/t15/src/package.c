#include "package.h"

#include <string.h>

#include "fwpk.h"

#define HEADER_SIZE 24
#define ENTRY_SIZE 16

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

/* True if size bytes at offset lie inside the package. */
static int within(const struct fw_package *pkg, uint32_t offset, uint32_t size)
{
    return offset <= pkg->len && size <= pkg->len - offset;
}

static int read_section(const struct fw_package *pkg, const uint8_t *p, struct fw_section *sec)
{
    sec->kind = p[0];
    sec->encoding = p[1];
    sec->unit = p[2];
    sec->name = p[3];
    sec->offset = get32(p + 4);
    sec->stored = get32(p + 8);
    sec->size = get32(p + 12);

    if (sec->encoding > FWPK_RLE || sec->unit > FWPK_UNIT_MAX)
        return FWPK_ERR_SECTION;
    if (sec->name >= pkg->name_count)
        return FWPK_ERR_NAME;
    if (sec->size > FWPK_SECTION_MAX)
        return FWPK_ERR_SIZE;
    if (sec->encoding == FWPK_RAW && sec->stored != sec->size)
        return FWPK_ERR_SIZE;
    if (!within(pkg, sec->offset, sec->stored))
        return FWPK_ERR_TRUNCATED;
    return FWPK_OK;
}

static int read_manifest(const struct fw_package *pkg)
{
    const uint8_t *p = pkg->data + pkg->manifest_offset;
    uint32_t left = pkg->manifest_size;
    unsigned i;

    for (i = 0; i < pkg->name_count; i++) {
        if (left == 0 || p[0] > left - 1)
            return FWPK_ERR_TRUNCATED;
        if (p[0] > FWPK_NAME_MAX)
            return FWPK_ERR_NAME;
        left -= p[0] + 1u;
        p += p[0] + 1u;
    }
    return FWPK_OK;
}

int package_open(struct fw_package *pkg, const uint8_t *data, size_t len)
{
    uint32_t table;
    unsigned i;
    int rc;

    if (len < HEADER_SIZE)
        return FWPK_ERR_TRUNCATED;
    if (memcmp(data, "FWPK", 4) != 0)
        return FWPK_ERR_MAGIC;

    pkg->data = data;
    pkg->len = len;
    pkg->board = data[4];
    pkg->section_count = data[5];
    pkg->name_count = data[6];
    pkg->revision = data[7];
    table = get32(data + 8);
    pkg->manifest_offset = get32(data + 12);
    pkg->manifest_size = get32(data + 16);
    pkg->entry = get32(data + 20);

    if (pkg->section_count == 0 || pkg->section_count > FWPK_SECTIONS_MAX || pkg->name_count == 0)
        return FWPK_ERR_COUNT;
    if (!within(pkg, table, pkg->section_count * ENTRY_SIZE))
        return FWPK_ERR_TRUNCATED;
    if (!within(pkg, pkg->manifest_offset, pkg->manifest_size))
        return FWPK_ERR_TRUNCATED;

    rc = read_manifest(pkg);
    for (i = 0; rc == FWPK_OK && i < pkg->section_count; i++)
        rc = read_section(pkg, data + table + i * ENTRY_SIZE, &pkg->sections[i]);
    return rc;
}
