#include "model.h"

#include <stdlib.h>
#include <string.h>

/*
 * Scene file: "SCN1", five u8 counts (strings, attributes, nodes, links, marks), then the tables.
 *   string     length u8 (1 to 15), text
 *   attribute  name string u8, kind u8, value i16
 *              kind 0 integer, 1 fixed point 8.8, 2 percent, 3 string index
 *   node       name string u8, parent node u8 (255 for a root), flags u8,
 *              first attribute u8, attribute count u8
 *              a parent comes before its children
 *   link       node u8, target node u8, style u8
 *              the node is an instance of the target: the children of the target are repeated below it
 *              the target and everything below it come before the node
 *   mark       node u8, label string u8, zoom u8 (tenths)
 * Numbers are little endian. Paths have at most 8 names.
 */
static int scene_load(struct scn_scene *sc, const uint8_t *data, size_t len)
{
    struct reader r;
    const uint8_t *magic;
    int rc;

    reader_init(&r, data, len);
    magic = reader_bytes(&r, 4);
    if (!magic)
        return SCN_ERR_TRUNCATED;
    if (memcmp(magic, "SCN1", 4) != 0)
        return SCN_ERR_MAGIC;
    sc->string_count = reader_u8(&r);
    sc->attr_count = reader_u8(&r);
    sc->node_count = reader_u8(&r);
    sc->link_count = reader_u8(&r);
    sc->mark_count = reader_u8(&r);
    if (r.failed)
        return SCN_ERR_TRUNCATED;

    rc = strings_load(sc, &r);
    if (rc == SCN_OK)
        rc = attrs_load(sc, &r);
    if (rc == SCN_OK)
        rc = nodes_load(sc, &r);
    if (rc == SCN_OK)
        rc = links_load(sc, &r);
    if (rc == SCN_OK)
        rc = marks_load(sc, &r);
    return rc;
}

int scn_dump(const uint8_t *data, size_t len, FILE *out)
{
    struct scn_scene sc;
    int rc;

    memset(&sc, 0, sizeof(sc));
    rc = scene_load(&sc, data, len);
    if (rc == SCN_OK)
        scene_print(&sc, out);
    free(sc.strings);
    free(sc.attrs);
    free(sc.nodes);
    free(sc.links);
    free(sc.marks);
    return rc;
}
