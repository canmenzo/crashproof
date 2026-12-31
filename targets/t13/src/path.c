#include "model.h"

#include <ctype.h>
#include <string.h>

/* Appends the names from the root down to crumb, each followed by a slash. */
static char *path_join(const struct scn_scene *sc, const struct scn_crumb *crumb, char *at)
{
    const struct scn_string *name = &sc->strings[sc->nodes[crumb->node].name];

    if (crumb->up)
        at = path_join(sc, crumb->up, at);
    memcpy(at, name->text, name->len);
    at += name->len;
    *at++ = '/';
    return at;
}

void path_print(const struct scn_scene *sc, const struct scn_crumb *crumb, FILE *out)
{
    char text[SCN_PATH_SIZE];
    char *end = path_join(sc, crumb, text);
    const char *p;

    for (p = text; p < end - 1; p++)
        fputc(isprint((unsigned char)*p) ? *p : '?', out);
}
