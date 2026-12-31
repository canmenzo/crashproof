#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "font.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static FILE *sink;

    if (!sink)
        sink = fopen("/dev/null", "w");
    fnt_dump(data, size, sink);
    return 0;
}
