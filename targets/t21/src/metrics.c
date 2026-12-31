#include "pack.h"

#include <stdlib.h>

/* Places every glyph of the sample text and works out the size of the canvas. */
int line_measure(const struct fnt_font *font, struct fnt_line *line)
{
    int pen = 0;
    int i;

    line->count = font->sample_len;
    line->glyphs = calloc((size_t)line->count + 1, sizeof(*line->glyphs));
    line->x = calloc((size_t)line->count + 1, sizeof(*line->x));
    if (!line->glyphs || !line->x)
        return FNT_ERR_NOMEM;
    for (i = 0; i < line->count; i++) {
        int index = charmap_glyph(font, font->sample[i]);
        const struct fnt_glyph *g = &font->glyphs[index];

        if (i > 0)
            pen += kern_amount(font, line->glyphs[i - 1], index);
        if (pen < 0)
            pen = 0;
        line->glyphs[i] = index;
        line->x[i] = pen + g->left;
        if (line->width < line->x[i] + g->width)
            line->width = line->x[i] + g->width;
        pen += g->advance + font->weight;
    }
    line->x[line->count] = pen;
    line->stride = (line->width + font->weight + 7) / 8;
    return FNT_OK;
}
