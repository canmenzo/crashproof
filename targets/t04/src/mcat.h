#ifndef MCAT_H
#define MCAT_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define MCAT_OK 0
#define MCAT_ERR_TRUNCATED -1
#define MCAT_ERR_MAGIC -2
#define MCAT_ERR_RANGE -3
#define MCAT_ERR_KIND -4

/* Lists every message of a catalog on out. */
int mcat_dump(const uint8_t *data, size_t len, FILE *out);

#endif
