#include "pack.h"

#include <stdlib.h>

static int glyph_read(struct fnt_font *font, struct cursor *c, struct fnt_glyph *g)
{
    g->width = cursor_u8(c);
    g->left = cursor_u8(c);
    g->advance = cursor_u8(c);
    g->flags = cursor_u8(c);
    g->base = (int8_t)cursor_u8(c);
    g->offset = cursor_u16(c);
    g->name_len = cursor_u8(c);
    g->name = cursor_bytes(c, g->name_len);
    if (c->failed)
        return FNT_ERR_TRUNCATED;
    if (g->width > FNT_MAX_WIDTH || g->name_len > FNT_NAME_MAX)
        return FNT_ERR_GLYPH;
    if (g->base < -1 || g->base >= font->glyph_count)
        return FNT_ERR_GLYPH;
    g->row_bytes = (uint8_t)((g->width + 7) / 8);
    if (g->offset + g->row_bytes * font->height > font->bitmap_len)
        return FNT_ERR_GLYPH;
    return FNT_OK;
}

int glyphs_load(struct fnt_font *font, struct cursor *c)
{
    int i, rc;

    font->glyphs = calloc((size_t)font->glyph_count, sizeof(*font->glyphs));
    if (!font->glyphs)
        return FNT_ERR_NOMEM;
    for (i = 0; i < font->glyph_count; i++) {
        rc = glyph_read(font, c, &font->glyphs[i]);
        if (rc != FNT_OK)
            return rc;
    }
    font->bitmap = cursor_bytes(c, (size_t)font->bitmap_len);
    return font->bitmap ? FNT_OK : FNT_ERR_TRUNCATED;
}

/* Counts the set bits of a glyph, padding included. */
int glyph_ink(const struct fnt_font *font, const struct fnt_glyph *g)
{
    static const uint8_t bits[16] = { 0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4 };
    const uint8_t *p = font->bitmap + g->offset;
    int left = g->row_bytes * font->height;
    int ink = 0;

    while (left-- > 0) {
        ink += bits[*p >> 4] + bits[*p & 15];
        p++;
    }
    return ink;
}
