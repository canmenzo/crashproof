#ifndef RSB_H
#define RSB_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define RSB_OK 0
#define RSB_ERR_TRUNCATED -1
#define RSB_ERR_MAGIC -2
#define RSB_ERR_SLOT -3
#define RSB_ERR_OPCODE -4
#define RSB_ERR_NOMEM -5

/* Runs a string bundle script and writes its output to out. */
int rsb_run(const uint8_t *data, size_t len, FILE *out);

#endif
