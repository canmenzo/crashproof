#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "pix.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static FILE *sink;
    struct pix_image img;

    if (!sink)
        sink = fopen("/dev/null", "w");
    if (pix_parse(data, size, &img) == PIX_OK)
        pix_print(&img, sink);
    pix_free(&img);
    return 0;
}
