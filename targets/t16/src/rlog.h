#ifndef RLOG_H
#define RLOG_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define RLOG_OK 0
#define RLOG_ERR_TRUNCATED -1
#define RLOG_ERR_MAGIC -2
#define RLOG_ERR_OP -3
#define RLOG_ERR_RECORD -4
#define RLOG_ERR_VALUE -5
#define RLOG_ERR_NOMEM -6

/* Replays a journal into an empty table and writes a summary of the result to out. */
int rlog_replay(const uint8_t *data, size_t len, FILE *out);

#endif
