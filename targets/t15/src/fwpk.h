#ifndef FWPK_H
#define FWPK_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define FWPK_OK 0
#define FWPK_ERR_TRUNCATED -1
#define FWPK_ERR_MAGIC -2
#define FWPK_ERR_COUNT -3
#define FWPK_ERR_SECTION -4
#define FWPK_ERR_SIZE -5
#define FWPK_ERR_NAME -6
#define FWPK_ERR_STREAM -7
#define FWPK_ERR_CONFIG -8
#define FWPK_ERR_NOMEM -9

/* Unpacks a firmware package in memory and writes a description of it to out. */
int fwpk_dump(const uint8_t *data, size_t len, FILE *out);

#endif
