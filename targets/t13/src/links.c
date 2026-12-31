#include "model.h"

#include <stdlib.h>

static int link_read(struct scn_scene *sc, struct reader *r, struct scn_link *link)
{
    link->node = reader_u8(r);
    link->target = reader_u8(r);
    link->style = reader_u8(r);
    if (r->failed)
        return SCN_ERR_TRUNCATED;
    if (link->node >= sc->node_count || link->target >= sc->node_count)
        return SCN_ERR_INDEX;
    if (sc->nodes[link->target].last >= link->node)
        return SCN_ERR_LINK;
    if (sc->nodes[link->node].target != SCN_NONE)
        return SCN_ERR_LINK;
    sc->nodes[link->node].target = link->target;
    return SCN_OK;
}

/* An instance is as tall as the node it repeats. */
static int link_measure(struct scn_scene *sc, unsigned index)
{
    const struct scn_node *node = &sc->nodes[index];
    unsigned height = sc->nodes[node->target].height;

    if (node->level + height > SCN_MAX_DEPTH)
        return SCN_ERR_DEPTH;
    nodes_raise(sc, index, height);
    return SCN_OK;
}

int links_load(struct scn_scene *sc, struct reader *r)
{
    unsigned i;
    int rc = SCN_OK;

    sc->links = calloc(sc->link_count + 1, sizeof(*sc->links));
    if (!sc->links)
        return SCN_ERR_NOMEM;
    for (i = 0; i < sc->link_count && rc == SCN_OK; i++)
        rc = link_read(sc, r, &sc->links[i]);
    for (i = 0; i < sc->node_count && rc == SCN_OK; i++)
        if (sc->nodes[i].target != SCN_NONE)
            rc = link_measure(sc, i);
    return rc;
}

void links_print(const struct scn_scene *sc, FILE *out)
{
    static const char *const styles[4] = { "plain", "mirrored", "tinted", "ghost" };
    unsigned i;

    for (i = 0; i < sc->link_count; i++) {
        const struct scn_link *link = &sc->links[i];

        fputs("link ", out);
        string_print(sc, sc->nodes[link->node].name, out);
        fputs(" -> ", out);
        string_print(sc, sc->nodes[link->target].name, out);
        fprintf(out, " (%s)\n", styles[link->style & 3]);
    }
}
