#include "model.h"

#include <stdlib.h>

int marks_load(struct scn_scene *sc, struct reader *r)
{
    unsigned i;

    sc->marks = calloc(sc->mark_count + 1, sizeof(*sc->marks));
    if (!sc->marks)
        return SCN_ERR_NOMEM;
    for (i = 0; i < sc->mark_count; i++) {
        struct scn_mark *m = &sc->marks[i];

        m->node = reader_u8(r);
        m->label = reader_u8(r);
        m->zoom = reader_u8(r);
        if (r->failed)
            return SCN_ERR_TRUNCATED;
        if (m->node >= sc->node_count || m->label >= sc->string_count)
            return SCN_ERR_INDEX;
    }
    return SCN_OK;
}

static void mark_path(const struct scn_scene *sc, unsigned index, FILE *out)
{
    struct scn_crumb chain[SCN_MAX_DEPTH];
    struct scn_crumb *c = chain;

    c->node = index;
    while (sc->nodes[c->node].parent != SCN_NONE) {
        c->up = c + 1;
        c[1].node = sc->nodes[c->node].parent;
        c++;
    }
    c->up = NULL;
    path_print(sc, chain, out);
}

void marks_print(const struct scn_scene *sc, FILE *out)
{
    unsigned i;

    for (i = 0; i < sc->mark_count; i++) {
        const struct scn_mark *m = &sc->marks[i];

        fputs("mark ", out);
        string_print(sc, m->label, out);
        fputs(": ", out);
        mark_path(sc, m->node, out);
        fprintf(out, " at %u.%ux\n", m->zoom / 10u, m->zoom % 10u);
    }
}
