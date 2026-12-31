#ifndef VALUE_H
#define VALUE_H

#include <stdint.h>

#include "table.h"

/* Gives an entry a new value whose first label bytes are the label. */
int value_store(struct entry *e, const uint8_t *data, uint32_t length, uint16_t label);

/* Adds bytes to the end of the value. */
int value_append(struct entry *e, const uint8_t *data, uint32_t length);

/* Shortens the value to length bytes and gives the rest of the memory back. */
int value_trunc(struct entry *e, uint32_t length);

#endif
