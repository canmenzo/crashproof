#include <stdio.h>
#include <stdlib.h>

#include "pix.h"

int main(int argc, char **argv)
{
    struct pix_image img;
    uint8_t *buf;
    FILE *f;
    long size;
    int rc;

    if (argc != 2) {
        fprintf(stderr, "usage: %s FILE\n", argv[0]);
        return 2;
    }
    f = fopen(argv[1], "rb");
    if (!f) {
        perror(argv[1]);
        return 2;
    }
    fseek(f, 0, SEEK_END);
    size = ftell(f);
    rewind(f);
    if (size < 0) {
        fclose(f);
        return 2;
    }
    buf = malloc(size > 0 ? (size_t)size : 1);
    if (!buf || fread(buf, 1, (size_t)size, f) != (size_t)size) {
        fprintf(stderr, "read failed\n");
        fclose(f);
        free(buf);
        return 2;
    }
    fclose(f);

    rc = pix_parse(buf, (size_t)size, &img);
    if (rc == PIX_OK)
        pix_print(&img, stdout);
    else
        printf("error %d\n", rc);
    pix_free(&img);
    free(buf);
    return rc == PIX_OK ? 0 : 1;
}
