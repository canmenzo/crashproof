#include "pack.h"

#include <stdlib.h>

int charmap_load(struct fnt_font *font, struct cursor *c)
{
    int i;

    font->ranges = calloc((size_t)font->range_count + 1, sizeof(*font->ranges));
    if (!font->ranges)
        return FNT_ERR_NOMEM;
    for (i = 0; i < font->range_count; i++) {
        struct fnt_range *range = &font->ranges[i];

        range->first = cursor_u8(c);
        range->last = cursor_u8(c);
        range->delta = (int16_t)cursor_u16(c);
        if (c->failed)
            return FNT_ERR_TRUNCATED;
        if (range->first > range->last)
            return FNT_ERR_RANGE;
    }
    return FNT_OK;
}

/* The first range that covers a character, or NULL. */
const struct fnt_range *charmap_range(const struct fnt_font *font, unsigned code)
{
    int i;

    for (i = 0; i < font->range_count; i++)
        if (code >= font->ranges[i].first && code <= font->ranges[i].last)
            return &font->ranges[i];
    return NULL;
}

int range_glyph(const struct fnt_range *range, unsigned code)
{
    return (int)code + range->delta;
}

/* The glyph for a character. Glyph 0 stands in for characters the font does not have. */
int charmap_glyph(const struct fnt_font *font, unsigned code)
{
    const struct fnt_range *range = charmap_range(font, code);
    int index = range ? range_glyph(range, code) : 0;

    return index >= 0 && index < font->glyph_count ? index : 0;
}
