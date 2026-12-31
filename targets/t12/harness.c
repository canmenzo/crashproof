#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "arx.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static FILE *sink;
    struct arx_index idx;

    if (!sink)
        sink = fopen("/dev/null", "w");
    if (arx_parse(data, size, &idx) == ARX_OK)
        arx_print(&idx, sink);
    arx_free(&idx);
    return 0;
}
