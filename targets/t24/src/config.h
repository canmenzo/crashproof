#ifndef CONFIG_H
#define CONFIG_H

#include <stdint.h>
#include <stdio.h>

/*
 * A config section is a list of settings: tag u8, length u8, value.
 * Values of one to four bytes are numbers, anything else is text.
 */
#define CONFIG_ITEMS_MAX 64

/* Walks the settings of an unpacked config section. */
int config_scan(const uint8_t *p, uint32_t size);

void config_print(const uint8_t *p, uint32_t size, FILE *out);

#endif
