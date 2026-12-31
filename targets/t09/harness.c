#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "cfg.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static FILE *sink;
    struct cfg cfg;

    if (!sink)
        sink = fopen("/dev/null", "w");
    if (cfg_parse(data, size, &cfg) == CFG_OK)
        cfg_print(&cfg, sink);
    cfg_free(&cfg);
    return 0;
}
