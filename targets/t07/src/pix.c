#include "pix.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

/*
 * PIX1 file: 10 byte header, then chunks.
 *   header: "PIX1", width u16, height u16, depth u8, flags u8 (little endian)
 *   chunk:  tag u8, length u16, payload
 */
#define HEADER_SIZE 10
#define CHUNK_PALETTE 'P'
#define CHUNK_COMMENT 'C'
#define CHUNK_END 'E'

static uint16_t rd16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (p[1] << 8));
}

static int valid_depth(uint8_t depth)
{
    return depth == 1 || depth == 2 || depth == 4 || depth == 8;
}

static int read_palette(struct pix_image *img, const uint8_t *payload, uint16_t length)
{
    if (length == 0 || length % 3 != 0)
        return PIX_ERR_FORMAT;
    if (length / 3 > (1u << img->depth))
        return PIX_ERR_FORMAT;
    memcpy(img->palette, payload, length);
    img->ncolors = (uint16_t)(length / 3);
    return PIX_OK;
}

static int read_comment(struct pix_image *img, const uint8_t *payload, uint16_t length)
{
    char *text = malloc((size_t)length + 1);

    if (!text)
        return PIX_ERR_NOMEM;
    memcpy(text, payload, length);
    text[length] = '\0';
    free(img->comment);
    img->comment = text;
    return PIX_OK;
}

int pix_parse(const uint8_t *data, size_t len, struct pix_image *img)
{
    size_t pos = HEADER_SIZE;

    memset(img, 0, sizeof(*img));
    if (len < HEADER_SIZE)
        return PIX_ERR_TRUNCATED;
    if (memcmp(data, "PIX1", 4) != 0)
        return PIX_ERR_MAGIC;
    img->width = rd16(data + 4);
    img->height = rd16(data + 6);
    img->depth = data[8];
    img->flags = data[9];
    if (img->width == 0 || img->height == 0 || !valid_depth(img->depth))
        return PIX_ERR_FORMAT;

    img->palette = calloc((size_t)1 << img->depth, 3);
    if (!img->palette)
        return PIX_ERR_NOMEM;

    while (pos < len) {
        uint8_t tag;
        uint16_t length;
        int rc = PIX_OK;

        if (len - pos < 3)
            return PIX_ERR_TRUNCATED;
        tag = data[pos];
        length = rd16(data + pos + 1);
        pos += 3;
        if (len - pos < length)
            return PIX_ERR_TRUNCATED;

        if (tag == CHUNK_END)
            return PIX_OK;
        if (tag == CHUNK_PALETTE)
            rc = read_palette(img, data + pos, length);
        else if (tag == CHUNK_COMMENT)
            rc = read_comment(img, data + pos, length);
        /* unknown chunks are skipped */
        if (rc != PIX_OK)
            return rc;
        pos += length;
    }
    return PIX_OK;
}

void pix_free(struct pix_image *img)
{
    free(img->palette);
    free(img->comment);
    img->palette = NULL;
    img->comment = NULL;
}

void pix_print(const struct pix_image *img, FILE *out)
{
    uint64_t bits = (uint64_t)img->width * img->height * img->depth;
    unsigned i;
    int gray = 1;

    fprintf(out, "pix %ux%u depth %u flags 0x%02x\n", img->width, img->height, img->depth, img->flags);
    fprintf(out, "pixel bytes: %llu\n", (unsigned long long)((bits + 7) / 8));
    fprintf(out, "colors: %u\n", img->ncolors);
    for (i = 0; i < img->ncolors; i++) {
        const uint8_t *c = img->palette + (size_t)i * 3;

        fprintf(out, "  %3u #%02x%02x%02x\n", i, c[0], c[1], c[2]);
        if (c[0] != c[1] || c[1] != c[2])
            gray = 0;
    }
    if ((img->flags & PIX_FLAG_GRAY) && !gray)
        fprintf(out, "warning: gray flag set but palette has colour\n");
    if (img->comment) {
        const char *p;

        fputs("comment: ", out);
        for (p = img->comment; *p; p++)
            fputc(isprint((unsigned char)*p) ? *p : '?', out);
        fputc('\n', out);
    }
}
