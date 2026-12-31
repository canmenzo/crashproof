#include "model.h"

#include <ctype.h>
#include <stdlib.h>

int strings_load(struct scn_scene *sc, struct reader *r)
{
    unsigned i;

    sc->strings = calloc(sc->string_count + 1, sizeof(*sc->strings));
    if (!sc->strings)
        return SCN_ERR_NOMEM;
    for (i = 0; i < sc->string_count; i++) {
        struct scn_string *s = &sc->strings[i];

        s->len = reader_u8(r);
        s->text = reader_bytes(r, s->len);
        if (!s->text)
            return SCN_ERR_TRUNCATED;
        if (s->len == 0 || s->len > SCN_NAME_MAX)
            return SCN_ERR_NAME;
    }
    return SCN_OK;
}

void string_print(const struct scn_scene *sc, unsigned index, FILE *out)
{
    const struct scn_string *s = &sc->strings[index];
    unsigned i;

    for (i = 0; i < s->len; i++)
        fputc(isprint(s->text[i]) ? s->text[i] : '?', out);
}
