#ifndef ZMSG_H
#define ZMSG_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define ZM_OK 0
#define ZM_ERR_TRUNCATED -1
#define ZM_ERR_HEADER -2
#define ZM_ERR_SIZE -3
#define ZM_ERR_NAME -4
#define ZM_ERR_TYPE -5
#define ZM_ERR_DATA -6
#define ZM_ERR_CONFLICT -7
#define ZM_ERR_NOMEM -8

/* Reads one message, merges its records and writes a summary to out. */
int zmsg_run(const uint8_t *data, size_t len, FILE *out);

#endif
