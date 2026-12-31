#include "pack.h"

#include <stdlib.h>
#include <string.h>

/*
 * Font pack: "FNT1", then
 *   header   height u8 (1 to 24), weight u8 (0 to 3), glyphs u8, ranges u8, pairs u8,
 *            sample length u8 (up to 32), bitmap length u16
 *   range    first character u8, last character u8, delta i16
 *            glyph index = character + delta
 *   glyph    width u8 (up to 48), left u8, advance u8, flags u8, base glyph i8 (-1 for none),
 *            bitmap offset u16, name length u8 (up to 8), name
 *   bitmap   rows of all glyphs, top row first, each row padded to a whole byte, high bit leftmost
 *   pair     left character u8, right character u8, amount i8
 *   sample   text
 * Numbers are little endian. A weight above 0 makes strokes that many pixels wider.
 */
static int font_load(struct fnt_font *font, const uint8_t *data, size_t len)
{
    struct cursor c;
    const uint8_t *magic;
    int rc;

    cursor_init(&c, data, len);
    magic = cursor_bytes(&c, 4);
    if (!magic)
        return FNT_ERR_TRUNCATED;
    if (memcmp(magic, "FNT1", 4) != 0)
        return FNT_ERR_MAGIC;
    font->height = cursor_u8(&c);
    font->weight = cursor_u8(&c);
    font->glyph_count = cursor_u8(&c);
    font->range_count = cursor_u8(&c);
    font->pair_count = cursor_u8(&c);
    font->sample_len = cursor_u8(&c);
    font->bitmap_len = cursor_u16(&c);
    if (c.failed)
        return FNT_ERR_TRUNCATED;
    if (font->height < 1 || font->height > FNT_MAX_HEIGHT || font->weight > 3)
        return FNT_ERR_HEADER;
    if (font->glyph_count < 1 || font->sample_len > FNT_MAX_SAMPLE)
        return FNT_ERR_HEADER;

    rc = charmap_load(font, &c);
    if (rc == FNT_OK)
        rc = glyphs_load(font, &c);
    if (rc == FNT_OK)
        rc = kern_load(font, &c);
    if (rc != FNT_OK)
        return rc;
    font->sample = cursor_bytes(&c, (size_t)font->sample_len);
    return font->sample ? FNT_OK : FNT_ERR_TRUNCATED;
}

static int print_sample(const struct fnt_font *font, FILE *out)
{
    struct fnt_line line;
    int rc;

    memset(&line, 0, sizeof(line));
    rc = line_measure(font, &line);
    if (rc == FNT_OK)
        rc = line_render(font, &line);
    if (rc == FNT_OK) {
        const int *end = &line.x[line.count];

        fprintf(out, "sample: %d characters, %d pixels\n", line.count, line.width);
        line_print(font, &line, out);
        line_drop_canvas(&line);
        fprintf(out, "pen stops at %d\n", *end);
    }
    line_free(&line);
    return rc;
}

int fnt_dump(const uint8_t *data, size_t len, FILE *out)
{
    struct fnt_font font;
    int rc;

    memset(&font, 0, sizeof(font));
    rc = font_load(&font, data, len);
    if (rc == FNT_OK) {
        print_tables(&font, out);
        rc = print_sample(&font, out);
    }
    if (rc == FNT_OK)
        print_usage(&font, out);
    free(font.ranges);
    free(font.glyphs);
    free(font.pairs);
    return rc;
}
