#include "print.h"

#include <ctype.h>
#include <string.h>

#define PREVIEW 24

static const char *const op_names[] = {
    "put", "del", "rename", "append", "trunc", "join", "snapshot", "commit",
};

static void print_text(FILE *out, const uint8_t *p, uint32_t n)
{
    while (n--) {
        fputc(isprint(*p) ? *p : '.', out);
        p++;
    }
}

void print_missing(FILE *out, unsigned number, const struct record *rec)
{
    char name[RLOG_KEY_MAX + 1];
    char *p;

    memcpy(name, rec->key, rec->key_len);
    name[rec->key_len] = '\0';
    for (p = name; *p; p++) {
        if (!isprint((unsigned char)*p))
            *p = '.';
    }
    fprintf(out, "record %u: %s %s: no such entry\n", number, op_names[rec->op - 1], name);
}

void print_snaps(FILE *out, const struct snap_ring *ring)
{
    unsigned n = ring->taken > SNAP_KEEP ? ring->taken - SNAP_KEEP : 0;

    for (; n < ring->taken; n++) {
        const struct snap *s = snap_get(ring, n);

        fprintf(out, "snapshot %u at record %u: %u entries, %lu bytes, sum %08lx\n", n + 1, s->record,
                s->entries, (unsigned long)s->bytes, (unsigned long)s->sum);
    }
}

static void print_entry(FILE *out, const struct entry *e)
{
    uint32_t rest = e->length - e->label;

    fputs("  ", out);
    print_text(out, e->key, e->key_len);
    if (e->label) {
        fputs(" [", out);
        print_text(out, e->value, e->label);
        fputc(']', out);
    }
    fputs(" = ", out);
    print_text(out, e->value + e->label, rest < PREVIEW ? rest : PREVIEW);
    fprintf(out, "%s (%lu bytes, ", rest > PREVIEW ? "..." : "", (unsigned long)e->length);
    if (e->commit)
        fprintf(out, "commit %lu%s)\n", (unsigned long)e->commit, e->changed ? ", changed since" : "");
    else
        fputs("not committed)\n", out);
}

void print_table(FILE *out, const struct table *t)
{
    size_t i;

    for (i = 0; i < t->used; i++)
        print_entry(out, t->slots[i]);
}
