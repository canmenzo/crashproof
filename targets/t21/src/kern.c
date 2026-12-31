#include "pack.h"

#include <stdlib.h>

/* Pairs are stored by character in the file and by glyph in memory. Pairs outside the map are left out. */
int kern_load(struct fnt_font *font, struct cursor *c)
{
    int total = font->pair_count;

    font->pair_count = 0;
    font->pairs = calloc((size_t)total + 1, sizeof(*font->pairs));
    if (!font->pairs)
        return FNT_ERR_NOMEM;
    while (total-- > 0) {
        struct fnt_pair *pair = &font->pairs[font->pair_count];
        const struct fnt_range *left, *right;

        pair->left_code = cursor_u8(c);
        pair->right_code = cursor_u8(c);
        pair->amount = (int8_t)cursor_u8(c);
        if (c->failed)
            return FNT_ERR_TRUNCATED;
        left = charmap_range(font, pair->left_code);
        right = charmap_range(font, pair->right_code);
        if (!left || !right)
            continue;
        pair->left = charmap_glyph(font, pair->left_code);
        pair->right = charmap_glyph(font, pair->right_code);
        font->pair_count++;
    }
    return FNT_OK;
}

int kern_amount(const struct fnt_font *font, int left, int right)
{
    int i;

    for (i = 0; i < font->pair_count; i++)
        if (font->pairs[i].left == left && font->pairs[i].right == right)
            return font->pairs[i].amount;
    return 0;
}
