#include "value.h"

#include <stdlib.h>
#include <string.h>

#include "rlog.h"

static uint8_t *value_alloc(uint32_t length)
{
    return malloc(length ? length : 1);
}

int value_store(struct entry *e, const uint8_t *data, uint32_t length, uint16_t label)
{
    uint8_t *value = value_alloc(length);

    if (!value)
        return RLOG_ERR_NOMEM;
    memcpy(value, data, length);
    free(e->value);
    e->value = value;
    e->length = length;
    e->label = label;
    return RLOG_OK;
}

int value_append(struct entry *e, const uint8_t *data, uint32_t length)
{
    uint8_t *value = value_alloc(e->length + length);

    if (!value)
        return RLOG_ERR_NOMEM;
    if (e->length)
        memcpy(value, e->value, e->length);
    memcpy(value + e->length, data, length);
    free(e->value);
    e->value = value;
    e->length += length;
    return RLOG_OK;
}

int value_trunc(struct entry *e, uint32_t length)
{
    uint8_t *value;

    if (length >= e->length)
        return RLOG_OK;
    value = value_alloc(length);
    if (!value)
        return RLOG_ERR_NOMEM;
    memcpy(value, e->value, length);
    free(e->value);
    e->value = value;
    e->length = length;
    if (e->label > length)
        e->label = (uint16_t)length;
    return RLOG_OK;
}
