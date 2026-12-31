#ifndef FONT_H
#define FONT_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define FNT_OK 0
#define FNT_ERR_TRUNCATED -1
#define FNT_ERR_MAGIC -2
#define FNT_ERR_HEADER -3
#define FNT_ERR_RANGE -4
#define FNT_ERR_GLYPH -5
#define FNT_ERR_NOMEM -6

/* Reads a font pack, writes its tables and the rendered sample text to out. */
int fnt_dump(const uint8_t *data, size_t len, FILE *out);

#endif
