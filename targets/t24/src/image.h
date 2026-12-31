#ifndef IMAGE_H
#define IMAGE_H

#include <stdint.h>

#include "layout.h"
#include "package.h"

/* Allocates the image and unpacks every section into it. The caller frees it. */
int image_load(uint8_t **image, const struct fw_package *pkg, const struct fw_layout *lay);

/* Checksum of a range of the image. */
uint32_t image_sum(const uint8_t *p, uint32_t size);

#endif
