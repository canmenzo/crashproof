#ifndef NMEA_H
#define NMEA_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define NMEA_OK 0
#define NMEA_ERR_EMPTY -1

/* Decodes a log of NMEA style sentences, one per line, and writes a summary to out. */
int nmea_run(const uint8_t *data, size_t len, FILE *out);

#endif
