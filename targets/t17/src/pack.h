#ifndef PACK_H
#define PACK_H

#include <stdint.h>
#include <stdio.h>

#include "font.h"

#define FNT_MAX_HEIGHT 24
#define FNT_MAX_WIDTH 48
#define FNT_MAX_SAMPLE 32
#define FNT_NAME_MAX 8

/* Forward cursor over the file. After a short read it stays failed and returns zeros. */
struct cursor {
    const uint8_t *at;
    const uint8_t *end;
    int failed;
};

struct fnt_range {
    uint8_t first;
    uint8_t last;
    int16_t delta;        /* glyph index = character code + delta */
};

struct fnt_glyph {
    uint8_t width;
    uint8_t left;
    uint8_t advance;
    uint8_t flags;
    int8_t base;          /* glyph this one is derived from, -1 for none */
    uint8_t name_len;
    uint8_t row_bytes;
    uint16_t offset;      /* first bitmap byte */
    const uint8_t *name;
};

struct fnt_pair {
    uint8_t left_code;
    uint8_t right_code;
    int8_t amount;
    int left;             /* glyph indices */
    int right;
};

struct fnt_font {
    int height;
    int weight;           /* extra columns drawn to the right of every pixel */
    int glyph_count;
    int range_count;
    int pair_count;
    int sample_len;
    int bitmap_len;
    struct fnt_range *ranges;
    struct fnt_glyph *glyphs;
    struct fnt_pair *pairs;
    const uint8_t *bitmap;
    const uint8_t *sample;
};

/* The sample text laid out on one line. The canvas holds one bit per pixel. */
struct fnt_line {
    int count;
    int width;
    int stride;
    int *glyphs;
    int *x;
    uint8_t *canvas;
};

/* cursor.c */
void cursor_init(struct cursor *c, const uint8_t *data, size_t len);
const uint8_t *cursor_bytes(struct cursor *c, size_t count);
uint8_t cursor_u8(struct cursor *c);
uint16_t cursor_u16(struct cursor *c);

/* charmap.c */
int charmap_load(struct fnt_font *font, struct cursor *c);
const struct fnt_range *charmap_range(const struct fnt_font *font, unsigned code);
int range_glyph(const struct fnt_range *range, unsigned code);
int charmap_glyph(const struct fnt_font *font, unsigned code);

/* glyphs.c */
int glyphs_load(struct fnt_font *font, struct cursor *c);
int glyph_ink(const struct fnt_font *font, const struct fnt_glyph *g);

/* kern.c */
int kern_load(struct fnt_font *font, struct cursor *c);
int kern_amount(const struct fnt_font *font, int left, int right);

/* metrics.c */
int line_measure(const struct fnt_font *font, struct fnt_line *line);

/* render.c */
int line_render(const struct fnt_font *font, struct fnt_line *line);
void line_print(const struct fnt_font *font, const struct fnt_line *line, FILE *out);
void line_drop_canvas(struct fnt_line *line);
void line_free(struct fnt_line *line);

/* print.c */
void print_tables(const struct fnt_font *font, FILE *out);
void print_usage(const struct fnt_font *font, FILE *out);

#endif
