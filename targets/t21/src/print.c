#include "pack.h"

#include <ctype.h>
#include <string.h>

static void print_code(unsigned code, FILE *out)
{
    if (isgraph((int)code))
        fprintf(out, "'%c'", (int)code);
    else
        fprintf(out, "0x%02x", code);
}

static void print_name(const struct fnt_glyph *g, FILE *out)
{
    char name[FNT_NAME_MAX + 1];
    int i;

    memcpy(name, g->name, g->name_len);
    name[g->name_len] = '\0';
    for (i = 0; name[i]; i++)
        if (!isgraph((unsigned char)name[i]))
            name[i] = '?';
    fprintf(out, "%-8s", name);
}

static void print_glyph(const struct fnt_font *font, int index, FILE *out)
{
    static const char *const kinds[4] = { "letter", "mark", "digit", "symbol" };
    const struct fnt_glyph *g = &font->glyphs[index];

    fprintf(out, "glyph %d ", index);
    print_name(g, out);
    fprintf(out, " %s width %d left %d advance %d ink %d", kinds[g->flags & 3], g->width, g->left,
            g->advance, glyph_ink(font, g));
    if (g->base >= 0) {
        fputs(" from ", out);
        print_name(&font->glyphs[g->base], out);
    }
    fputc('\n', out);
}

static void print_range(const struct fnt_font *font, const struct fnt_range *range, FILE *out)
{
    fputs("map ", out);
    print_code(range->first, out);
    fputs(" to ", out);
    print_code(range->last, out);
    fprintf(out, " glyph %d\n", charmap_glyph(font, range->first));
}

/* The gap is the distance from the origin of the left glyph to the ink of the right one. */
static void print_pair(const struct fnt_font *font, const struct fnt_pair *pair, FILE *out)
{
    const struct fnt_glyph *left = &font->glyphs[pair->left];
    const struct fnt_glyph *right = &font->glyphs[pair->right];
    int gap = left->advance + pair->amount + right->left;

    fputs("kern ", out);
    print_code(pair->left_code, out);
    fputc(' ', out);
    print_code(pair->right_code, out);
    fprintf(out, " %d gap %d\n", pair->amount, gap);
}

void print_tables(const struct fnt_font *font, FILE *out)
{
    int i;

    fprintf(out, "font: height %d, weight %d, %d glyphs\n", font->height, font->weight, font->glyph_count);
    for (i = 0; i < font->glyph_count; i++)
        print_glyph(font, i, out);
    for (i = 0; i < font->range_count; i++)
        print_range(font, &font->ranges[i], out);
    for (i = 0; i < font->pair_count; i++)
        print_pair(font, &font->pairs[i], out);
}

/* Lists how often each character occurs in the sample text. */
void print_usage(const struct fnt_font *font, FILE *out)
{
    unsigned uses[256] = { 0 };
    int i;

    for (i = 0; i < font->sample_len; i++)
        uses[font->sample[i]]++;
    fputs("uses:", out);
    for (i = 0; i < 256; i++) {
        if (!uses[i])
            continue;
        fputc(' ', out);
        print_code((unsigned)i, out);
        fprintf(out, "x%u", uses[i]);
    }
    fputc('\n', out);
}
