#ifndef UNPACK_H
#define UNPACK_H

#include <stdint.h>

#include "package.h"

/* Writes the unpacked payload of a section, sec->size bytes, to dst. */
int unpack_section(const struct fw_section *sec, const uint8_t *src, uint8_t *dst);

#endif
