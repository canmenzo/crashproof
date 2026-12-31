#ifndef SCENE_H
#define SCENE_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define SCN_OK 0
#define SCN_ERR_TRUNCATED -1
#define SCN_ERR_MAGIC -2
#define SCN_ERR_INDEX -3
#define SCN_ERR_NAME -4
#define SCN_ERR_DEPTH -5
#define SCN_ERR_LINK -6
#define SCN_ERR_NOMEM -7

/* Reads a scene file and writes a listing of it to out. */
int scn_dump(const uint8_t *data, size_t len, FILE *out);

#endif
