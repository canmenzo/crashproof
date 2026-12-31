#include "pack.h"

#include <stdlib.h>

static void plot(struct fnt_line *line, int x, int y)
{
    line->canvas[y * line->stride + x / 8] |= (uint8_t)(0x80 >> (x % 8));
}

static void stamp(const struct fnt_font *font, struct fnt_line *line, const struct fnt_glyph *g, int x)
{
    const uint8_t *row = font->bitmap + g->offset;
    int y, column, extra;

    for (y = 0; y < font->height; y++) {
        for (column = 0; column < g->width; column++) {
            if (!(row[column / 8] & 0x80 >> (column % 8)))
                continue;
            for (extra = 0; extra <= font->weight; extra++)
                plot(line, x + column + extra, y);
        }
        row += g->row_bytes;
    }
}

int line_render(const struct fnt_font *font, struct fnt_line *line)
{
    int i;

    line->canvas = calloc((size_t)font->height, (size_t)line->stride);
    if (!line->canvas)
        return FNT_ERR_NOMEM;
    for (i = 0; i < line->count; i++)
        stamp(font, line, &font->glyphs[line->glyphs[i]], line->x[i]);
    return FNT_OK;
}

/* Writes the canvas as text, each row up to its last set pixel. */
void line_print(const struct fnt_font *font, const struct fnt_line *line, FILE *out)
{
    int x, y;

    for (y = 0; y < font->height; y++) {
        const uint8_t *row = line->canvas + y * line->stride;
        int end = line->stride * 8;

        while (end > 0 && !(row[(end - 1) / 8] & 0x80 >> ((end - 1) % 8)))
            end--;
        fputc('|', out);
        for (x = 0; x < end; x++)
            fputc(row[x / 8] & 0x80 >> (x % 8) ? '#' : '.', out);
        fputc('\n', out);
    }
}

void line_drop_canvas(struct fnt_line *line)
{
    free(line->canvas);
    line->canvas = NULL;
}

void line_free(struct fnt_line *line)
{
    line_drop_canvas(line);
    free(line->glyphs);
    free(line->x);
}
