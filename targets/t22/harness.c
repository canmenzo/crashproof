#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "scene.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static FILE *sink;

    if (!sink)
        sink = fopen("/dev/null", "w");
    scn_dump(data, size, sink);
    return 0;
}
