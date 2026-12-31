#include "mcat.h"

#include <ctype.h>
#include <string.h>

/*
 * Message catalog, little endian.
 *   header: "MCAT", language[2], message count u16
 *   index:  one record per message: id u16, kind u8, reserved u8, offset u16, length u16
 *   text:   message bytes, not NUL terminated; offsets are from the start of the file
 */
#define HDR_SIZE 8
#define REC_SIZE 8

static const char *const kind_names[] = { "info", "warning", "error", "fatal" };
#define NKINDS (sizeof(kind_names) / sizeof(kind_names[0]))

static uint16_t rd16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (p[1] << 8));
}

static void print_text(FILE *out, const uint8_t *text, size_t length)
{
    size_t i;

    fputc('"', out);
    for (i = 0; i < length; i++) {
        uint8_t c = text[i];

        if (c == '"' || c == '\\')
            fprintf(out, "\\%c", c);
        else if (isprint(c))
            fputc(c, out);
        else
            fprintf(out, "\\x%02x", c);
    }
    fputc('"', out);
}

static int dump_record(const uint8_t *data, size_t len, size_t text_start, const uint8_t *rec,
                       FILE *out)
{
    uint16_t id = rd16(rec);
    uint8_t kind = rec[2];
    uint16_t offset = rd16(rec + 4);
    uint16_t length = rd16(rec + 6);

    if (kind >= NKINDS)
        return MCAT_ERR_KIND;
    if (offset < text_start || offset >= len || length > len - offset)
        return MCAT_ERR_RANGE;

    fprintf(out, "%5u %-7s ", id, kind_names[kind]);
    print_text(out, data + offset, length);
    fputc('\n', out);
    return MCAT_OK;
}

int mcat_dump(const uint8_t *data, size_t len, FILE *out)
{
    size_t text_start;
    uint16_t count, i;
    char lang[3];

    if (len < HDR_SIZE)
        return MCAT_ERR_TRUNCATED;
    if (memcmp(data, "MCAT", 4) != 0)
        return MCAT_ERR_MAGIC;
    lang[0] = isalpha(data[4]) ? (char)data[4] : '?';
    lang[1] = isalpha(data[5]) ? (char)data[5] : '?';
    lang[2] = '\0';
    count = rd16(data + 6);
    text_start = HDR_SIZE + (size_t)count * REC_SIZE;
    if (text_start > len)
        return MCAT_ERR_TRUNCATED;

    fprintf(out, "catalog %s, %u messages\n", lang, count);
    for (i = 0; i < count; i++) {
        int rc = dump_record(data, len, text_start, data + HDR_SIZE + (size_t)i * REC_SIZE, out);

        if (rc != MCAT_OK)
            return rc;
    }
    return MCAT_OK;
}
