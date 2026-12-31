#include "config.h"

#include <ctype.h>
#include <string.h>

#include "fwpk.h"

int config_scan(const uint8_t *p, uint32_t size)
{
    unsigned items = 0;

    while (size > 0) {
        if (size < 2 || p[1] > size - 2 || ++items > CONFIG_ITEMS_MAX)
            return FWPK_ERR_CONFIG;
        size -= p[1] + 2u;
        p += p[1] + 2u;
    }
    return FWPK_OK;
}

static void print_number(const uint8_t *p, unsigned length, FILE *out)
{
    uint32_t value = 0;

    while (length--)
        value = value << 8 | p[length];
    fprintf(out, "%lu", (unsigned long)value);
}

static void print_string(const uint8_t *p, uint8_t length, FILE *out)
{
    char text[256];
    unsigned i;

    memcpy(text, p, length);
    text[length] = '\0';
    for (i = 0; i < length; i++) {
        if (!isprint((unsigned char)text[i]))
            text[i] = '.';
    }
    fprintf(out, "\"%s\"", text);
}

void config_print(const uint8_t *p, uint32_t size, FILE *out)
{
    uint8_t seen[256] = {0};
    const uint8_t *end = p + size;

    while (p != end) {
        fprintf(out, "    %02x%s = ", p[0], seen[p[0]]++ ? " (again)" : "");
        if (p[1] >= 1 && p[1] <= 4)
            print_number(p + 2, p[1], out);
        else
            print_string(p + 2, p[1], out);
        fputc('\n', out);
        p += p[1] + 2;
    }
}
