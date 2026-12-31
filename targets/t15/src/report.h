#ifndef REPORT_H
#define REPORT_H

#include <stdint.h>
#include <stdio.h>

#include "layout.h"
#include "names.h"
#include "package.h"

/* Prints the package, one line per section, with the settings of config sections. */
void report_print(const struct fw_package *pkg, const struct fw_names *names,
                  const struct fw_layout *lay, const uint8_t *image, FILE *out);

#endif
