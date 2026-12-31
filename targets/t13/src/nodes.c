#include "model.h"

#include <stdlib.h>

static int node_read(struct scn_scene *sc, struct reader *r, struct scn_node *node, unsigned index)
{
    node->name = reader_u8(r);
    node->parent = reader_u8(r);
    node->flags = reader_u8(r);
    node->attr_first = reader_u8(r);
    node->attr_count = reader_u8(r);
    if (r->failed)
        return SCN_ERR_TRUNCATED;
    if (node->name >= sc->string_count)
        return SCN_ERR_INDEX;
    if ((unsigned)node->attr_first + node->attr_count > sc->attr_count)
        return SCN_ERR_INDEX;
    if (node->parent != SCN_NONE && node->parent >= index)
        return SCN_ERR_INDEX;
    node->target = SCN_NONE;
    node->first_child = SCN_NONE;
    node->next_sibling = SCN_NONE;
    node->last = (uint8_t)index;
    node->height = 0;
    return SCN_OK;
}

/* Records that a node has at least height levels below it, and passes that on to its parents. */
void nodes_raise(struct scn_scene *sc, unsigned index, unsigned height)
{
    while (sc->nodes[index].height < height) {
        sc->nodes[index].height = height++;
        if (sc->nodes[index].parent == SCN_NONE)
            break;
        index = sc->nodes[index].parent;
    }
}

int nodes_load(struct scn_scene *sc, struct reader *r)
{
    unsigned i;
    int rc;

    sc->nodes = calloc(sc->node_count + 1, sizeof(*sc->nodes));
    if (!sc->nodes)
        return SCN_ERR_NOMEM;
    for (i = 0; i < sc->node_count; i++) {
        struct scn_node *node = &sc->nodes[i];

        rc = node_read(sc, r, node, i);
        if (rc != SCN_OK)
            return rc;
        node->level = 1;
        if (node->parent != SCN_NONE) {
            node->level = sc->nodes[node->parent].level + 1;
            nodes_raise(sc, node->parent, 1);
        }
        if (node->level > SCN_MAX_DEPTH)
            return SCN_ERR_DEPTH;
    }
    for (i = sc->node_count; i-- > 0;) {
        struct scn_node *node = &sc->nodes[i];
        struct scn_node *parent;

        if (node->parent == SCN_NONE)
            continue;
        parent = &sc->nodes[node->parent];
        node->next_sibling = parent->first_child;
        parent->first_child = (uint8_t)i;
        if (parent->last < node->last)
            parent->last = node->last;
    }
    return SCN_OK;
}
