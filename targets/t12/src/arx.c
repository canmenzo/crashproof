#include "arx.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

/*
 * ARX archive index, little endian.
 *   header: "ARX\0", version u16, flags u16, entry count u32
 *   entry:  name[16] (NUL padded), offset u32, size u32
 * File data follows the entry table; offsets are from the start of the file.
 */
#define HDR_SIZE 12
#define ENTRY_SIZE 24

static uint16_t rd16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (p[1] << 8));
}

static uint32_t rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void read_entry(struct arx_entry *e, const uint8_t *p)
{
    memcpy(e->name, p, ARX_NAME_LEN);
    e->name[ARX_NAME_LEN - 1] = '\0';
    e->offset = rd32(p + 16);
    e->size = rd32(p + 20);
}

int arx_parse(const uint8_t *data, size_t len, struct arx_index *idx)
{
    uint32_t count, i;
    size_t table_bytes;

    memset(idx, 0, sizeof(*idx));
    if (len < HDR_SIZE)
        return ARX_ERR_TRUNCATED;
    if (memcmp(data, "ARX\0", 4) != 0)
        return ARX_ERR_MAGIC;
    idx->version = rd16(data + 4);
    idx->flags = rd16(data + 6);
    idx->file_size = len;
    if (idx->version != 1)
        return ARX_ERR_VERSION;

    count = rd32(data + 8);
    if (count > (len - HDR_SIZE) / ENTRY_SIZE)
        return ARX_ERR_TRUNCATED;
    table_bytes = (size_t)count * ENTRY_SIZE;

    idx->entries = malloc(table_bytes ? table_bytes : 1);
    if (!idx->entries)
        return ARX_ERR_NOMEM;
    for (i = 0; i < count; i++)
        read_entry(&idx->entries[i], data + HDR_SIZE + (size_t)i * ENTRY_SIZE);
    idx->count = count;
    return ARX_OK;
}

void arx_free(struct arx_index *idx)
{
    free(idx->entries);
    idx->entries = NULL;
    idx->count = 0;
}

static void print_name(const char *name, FILE *out)
{
    int width = 0;

    for (; *name; name++, width++)
        fputc(isprint((unsigned char)*name) ? *name : '?', out);
    for (; width < ARX_NAME_LEN; width++)
        fputc(' ', out);
}

void arx_print(const struct arx_index *idx, FILE *out)
{
    uint64_t data_start = HDR_SIZE + (uint64_t)idx->count * ENTRY_SIZE;
    uint64_t total = 0;
    uint32_t i, bad = 0;

    fprintf(out, "arx v%u flags 0x%04x entries %lu\n", idx->version, idx->flags,
            (unsigned long)idx->count);
    for (i = 0; i < idx->count; i++) {
        const struct arx_entry *e = &idx->entries[i];
        uint64_t end = (uint64_t)e->offset + e->size;
        int ok = e->offset >= data_start && end <= idx->file_size;

        print_name(e->name, out);
        fprintf(out, " %10lu %10lu%s\n", (unsigned long)e->offset, (unsigned long)e->size,
                ok ? "" : "  (out of range)");
        total += e->size;
        if (!ok)
            bad++;
    }
    fprintf(out, "total %llu bytes, %lu bad\n", (unsigned long long)total, (unsigned long)bad);
}
