#ifndef MODEL_H
#define MODEL_H

#include <stdint.h>
#include <stdio.h>

#include "reader.h"
#include "scene.h"

#define SCN_NONE 0xff
#define SCN_NAME_MAX 15
#define SCN_MAX_DEPTH 8
#define SCN_PATH_SIZE (SCN_MAX_DEPTH * (SCN_NAME_MAX + 1))
#define SCN_MAX_ROWS 500

enum { ATTR_INT = 0, ATTR_FIXED = 1, ATTR_PERCENT = 2, ATTR_TEXT = 3 };

struct scn_string {
    const uint8_t *text;
    uint8_t len;
};

struct scn_attr {
    uint8_t name;
    uint8_t kind;
    int16_t value;
};

struct scn_node {
    uint8_t name;
    uint8_t parent;
    uint8_t flags;
    uint8_t attr_first;
    uint8_t attr_count;
    uint8_t target;       /* node whose children also appear below this one */
    uint8_t first_child;
    uint8_t next_sibling;
    uint8_t last;         /* highest node index in this subtree */
    unsigned level;       /* 1 for a root */
    unsigned height;      /* levels below this node */
};

struct scn_link {
    uint8_t node;
    uint8_t target;
    uint8_t style;
};

struct scn_mark {
    uint8_t node;
    uint8_t label;
    uint8_t zoom;
};

struct scn_scene {
    struct scn_string *strings;
    struct scn_attr *attrs;
    struct scn_node *nodes;
    struct scn_link *links;
    struct scn_mark *marks;
    unsigned string_count;
    unsigned attr_count;
    unsigned node_count;
    unsigned link_count;
    unsigned mark_count;
};

/* One step of a path, linked towards the root. */
struct scn_crumb {
    const struct scn_crumb *up;
    unsigned node;
};

/* strings.c */
int strings_load(struct scn_scene *sc, struct reader *r);
void string_print(const struct scn_scene *sc, unsigned index, FILE *out);

/* attrs.c */
int attrs_load(struct scn_scene *sc, struct reader *r);
void attrs_print(const struct scn_scene *sc, const struct scn_node *node, FILE *out);

/* nodes.c */
int nodes_load(struct scn_scene *sc, struct reader *r);
void nodes_raise(struct scn_scene *sc, unsigned index, unsigned height);

/* links.c */
int links_load(struct scn_scene *sc, struct reader *r);
void links_print(const struct scn_scene *sc, FILE *out);

/* marks.c */
int marks_load(struct scn_scene *sc, struct reader *r);
void marks_print(const struct scn_scene *sc, FILE *out);

/* path.c */
void path_print(const struct scn_scene *sc, const struct scn_crumb *crumb, FILE *out);

/* print.c */
void scene_print(const struct scn_scene *sc, FILE *out);

#endif
