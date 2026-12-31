#ifndef NAMES_H
#define NAMES_H

#include <stdint.h>

#include "package.h"

/* The manifest strings, each one terminated, back to back in one block. */
struct fw_names {
    char *pool;
    uint16_t pool_size;
    uint16_t start[256];
};

int names_build(struct fw_names *names, const struct fw_package *pkg);
void names_free(struct fw_names *names);

/* The name a section refers to. */
const char *names_get(const struct fw_names *names, const struct fw_section *sec);

#endif
