#include "model.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

int attrs_load(struct scn_scene *sc, struct reader *r)
{
    unsigned i;

    sc->attrs = calloc(sc->attr_count + 1, sizeof(*sc->attrs));
    if (!sc->attrs)
        return SCN_ERR_NOMEM;
    for (i = 0; i < sc->attr_count; i++) {
        struct scn_attr *a = &sc->attrs[i];

        a->name = reader_u8(r);
        a->kind = reader_u8(r) & 3;
        a->value = reader_i16(r);
        if (r->failed)
            return SCN_ERR_TRUNCATED;
        if (a->name >= sc->string_count)
            return SCN_ERR_INDEX;
        if (a->kind == ATTR_TEXT && (a->value < 0 || (unsigned)a->value >= sc->string_count))
            return SCN_ERR_INDEX;
    }
    return SCN_OK;
}

/* Attribute names are listed in upper case. */
static void attr_label(const struct scn_string *name, FILE *out)
{
    char label[SCN_NAME_MAX + 1];
    unsigned i;

    memcpy(label, name->text, name->len);
    label[name->len] = '\0';
    for (i = 0; label[i]; i++)
        label[i] = isprint((unsigned char)label[i]) ? (char)toupper((unsigned char)label[i]) : '?';
    fputs(label, out);
}

static void attr_value(const struct scn_scene *sc, const struct scn_attr *a, FILE *out)
{
    int magnitude = abs(a->value);

    switch (a->kind) {
    case ATTR_INT:
        fprintf(out, "%d", a->value);
        break;
    case ATTR_FIXED:
        fprintf(out, "%s%d.%02d", a->value < 0 ? "-" : "", magnitude >> 8, (magnitude & 255) * 100 / 256);
        break;
    case ATTR_PERCENT:
        fprintf(out, "%d%%", a->value);
        break;
    default:
        string_print(sc, (unsigned)a->value, out);
        break;
    }
}

void attrs_print(const struct scn_scene *sc, const struct scn_node *node, FILE *out)
{
    const struct scn_attr *a = sc->attrs + node->attr_first;
    const struct scn_attr *end = a + node->attr_count;

    for (; a < end; a++) {
        fputc(' ', out);
        attr_label(&sc->strings[a->name], out);
        fputc('=', out);
        attr_value(sc, a, out);
    }
}
