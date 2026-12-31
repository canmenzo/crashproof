#ifndef PIX_H
#define PIX_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define PIX_OK 0
#define PIX_ERR_TRUNCATED -1
#define PIX_ERR_MAGIC -2
#define PIX_ERR_FORMAT -3
#define PIX_ERR_NOMEM -4

#define PIX_FLAG_GRAY 0x01

struct pix_image {
    uint16_t width;
    uint16_t height;
    uint8_t depth; /* bits per pixel: 1, 2, 4 or 8 */
    uint8_t flags;
    uint16_t ncolors;
    uint8_t *palette; /* RGB triples */
    char *comment;
};

/* Always call pix_free afterwards, also when parsing fails. */
int pix_parse(const uint8_t *data, size_t len, struct pix_image *img);
void pix_free(struct pix_image *img);
void pix_print(const struct pix_image *img, FILE *out);

#endif
