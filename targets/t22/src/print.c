#include "model.h"

struct listing {
    const struct scn_scene *sc;
    FILE *out;
    unsigned rows;
};

static const char *const node_kinds[8] = {
    "group", "mesh", "light", "camera", "bone", "sound", "volume", "helper",
};

static void list_node(struct listing *ls, unsigned index, const struct scn_crumb *up);

static void list_children(struct listing *ls, unsigned index, const struct scn_crumb *up)
{
    unsigned child = ls->sc->nodes[index].first_child;

    while (child != SCN_NONE) {
        list_node(ls, child, up);
        child = ls->sc->nodes[child].next_sibling;
    }
}

/* Writes the row of a node, then its own children, then those it repeats from its target. */
static void list_node(struct listing *ls, unsigned index, const struct scn_crumb *up)
{
    const struct scn_node *node = &ls->sc->nodes[index];
    struct scn_crumb here = { up, index };

    if (ls->rows >= SCN_MAX_ROWS)
        return;
    ls->rows++;
    path_print(ls->sc, &here, ls->out);
    fprintf(ls->out, " [%s]%s", node_kinds[node->flags & 7], node->flags & 0x80 ? " hidden" : "");
    attrs_print(ls->sc, node, ls->out);
    fputc('\n', ls->out);
    list_children(ls, index, &here);
    if (node->target != SCN_NONE)
        list_children(ls, node->target, &here);
}

static void print_levels(const struct scn_scene *sc, FILE *out)
{
    unsigned per_level[SCN_MAX_DEPTH + 1] = { 0 };
    unsigned i;

    for (i = 0; i < sc->node_count; i++)
        per_level[sc->nodes[i].level]++;
    fputs("levels:", out);
    for (i = 1; i <= SCN_MAX_DEPTH && per_level[i]; i++)
        fprintf(out, " %u", per_level[i]);
    fputc('\n', out);
}

void scene_print(const struct scn_scene *sc, FILE *out)
{
    struct listing ls = { sc, out, 0 };
    unsigned i;

    fprintf(out, "scene: %u nodes, %u links, %u marks\n", sc->node_count, sc->link_count, sc->mark_count);
    print_levels(sc, out);
    for (i = 0; i < sc->node_count; i++)
        if (sc->nodes[i].parent == SCN_NONE)
            list_node(&ls, i, NULL);
    if (ls.rows >= SCN_MAX_ROWS)
        fputs("(listing cut)\n", out);
    links_print(sc, out);
    marks_print(sc, out);
    fprintf(out, "%u rows\n", ls.rows);
}
