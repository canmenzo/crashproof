#include "record.h"

#include <ctype.h>

static const char *const section_labels[ZM_SECTIONS] = {"answers", "notes", "extra"};

static void print_addr(const uint8_t *p, FILE *out)
{
    fprintf(out, " %u.%u.%u.%u", p[0], p[1], p[2], p[3]);
}

static void print_wide(const uint8_t *p, FILE *out)
{
    int i;

    for (i = 0; i < 16; i += 2)
        fprintf(out, "%c%x", i ? ':' : ' ', (unsigned)(p[i] << 8 | p[i + 1]));
}

static void print_port(const uint8_t *p, FILE *out)
{
    static const char *const protocols[4] = {"any", "stream", "packet", "local"};

    fprintf(out, " %s/%u", protocols[p[0] & 3], (unsigned)(p[1] << 8 | p[2]));
}

static void print_strings(const struct zdata *d, FILE *out)
{
    const uint8_t *p = d->bytes;
    const uint8_t *end = p + d->len;

    while (p != end) {
        unsigned left = *p++;

        fputs(" \"", out);
        for (; left; left--, p++)
            fputc(isprint(*p) ? *p : '?', out);
        fputc('"', out);
    }
}

static void print_key(const struct zdata *d, FILE *out)
{
    static const char digits[] = "0123456789abcdef";
    char hex[2 * ZKEY_MAX + 1];
    char *h = hex;
    unsigned i;

    for (i = 0; i < d->len; i++) {
        *h++ = digits[d->bytes[i] >> 4];
        *h++ = digits[d->bytes[i] & 15];
    }
    *h = '\0';
    fprintf(out, " %s", hex);
}

static void print_items(const struct zrec *rec, FILE *out)
{
    unsigned i;

    for (i = 0; i < rec->data.len; i += ztypes[rec->type].width) {
        const uint8_t *item = rec->data.bytes + i;

        if (rec->type == ZT_ADDR)
            print_addr(item, out);
        else if (rec->type == ZT_WIDE)
            print_wide(item, out);
        else
            print_port(item, out);
    }
}

static void print_record(const struct zrec *rec, FILE *out)
{
    fprintf(out, "  %s %s ttl %u:", rec->name, ztypes[rec->type].label, rec->ttl);
    if (rec->type == ZT_TEXT)
        print_strings(&rec->data, out);
    else if (rec->type == ZT_ALIAS)
        fprintf(out, " %s", (const char *)rec->data.bytes);
    else if (rec->type == ZT_KEY)
        print_key(&rec->data, out);
    else
        print_items(rec, out);
    fputc('\n', out);
}

void zprint_message(const struct zmsg *msg, FILE *out)
{
    unsigned totals[ZT_COUNT] = {0};
    unsigned s, i;

    fprintf(out, "message %u (%s)\n", msg->id, msg->flags & 1 ? "reply" : "notice");
    for (s = 0; s < ZM_SECTIONS; s++) {
        const struct zsection *sec = &msg->sections[s];

        if (sec->count == 0)
            continue;
        fprintf(out, "%s: %u\n", section_labels[s], sec->count);
        for (i = 0; i < sec->count; i++) {
            print_record(&sec->recs[i], out);
            totals[sec->recs[i].type]++;
        }
    }
    fputs("totals:", out);
    for (i = 0; i < ZT_COUNT; i++)
        fprintf(out, " %s %u", ztypes[i].label, totals[i]);
    fputc('\n', out);
}
