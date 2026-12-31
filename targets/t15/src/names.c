#include "names.h"

#include <stdlib.h>
#include <string.h>

#include "fwpk.h"

int names_build(struct fw_names *names, const struct fw_package *pkg)
{
    const uint8_t *p = pkg->data + pkg->manifest_offset;
    char *text;
    unsigned i;

    names->pool_size = 0;
    for (i = 0; i < pkg->name_count; i++) {
        names->start[i] = names->pool_size;
        names->pool_size += p[0] + 1;
        p += p[0] + 1;
    }

    names->pool = malloc(names->pool_size);
    if (!names->pool)
        return FWPK_ERR_NOMEM;

    p = pkg->data + pkg->manifest_offset;
    for (i = 0; i < pkg->name_count; i++) {
        text = names->pool + names->start[i];
        memcpy(text, p + 1, p[0]);
        text[p[0]] = '\0';
        p += p[0] + 1;
    }
    return FWPK_OK;
}

void names_free(struct fw_names *names)
{
    free(names->pool);
    names->pool = NULL;
}

const char *names_get(const struct fw_names *names, const struct fw_section *sec)
{
    return names->pool + names->start[sec->name];
}
