#include "record.h"

#include <string.h>

#include "rlog.h"

#define HEADER_SIZE 8
#define RECORD_SIZE 6

static unsigned get16(const uint8_t *p)
{
    return p[0] | (unsigned)p[1] << 8;
}

static int check_record(const struct record *rec)
{
    switch (rec->op) {
    case OP_SNAPSHOT:
    case OP_COMMIT:
        return rec->key_len || rec->data_len ? RLOG_ERR_RECORD : RLOG_OK;
    case OP_PUT:
        if (rec->arg > rec->data_len || rec->data_len > RLOG_VALUE_MAX)
            return RLOG_ERR_VALUE;
        break;
    case OP_RENAME:
    case OP_JOIN:
        if (rec->data_len == 0 || rec->data_len > RLOG_KEY_MAX)
            return RLOG_ERR_RECORD;
        break;
    case OP_DEL:
    case OP_APPEND:
    case OP_TRUNC:
        break;
    default:
        return RLOG_ERR_OP;
    }
    if (rec->key_len == 0 || rec->key_len > RLOG_KEY_MAX)
        return RLOG_ERR_RECORD;
    return RLOG_OK;
}

int journal_open(struct journal *j, const uint8_t *data, size_t len)
{
    if (len < HEADER_SIZE)
        return RLOG_ERR_TRUNCATED;
    if (memcmp(data, "RLOG", 4) != 0 || data[4] != 1)
        return RLOG_ERR_MAGIC;
    j->data = data;
    j->len = len;
    j->pos = HEADER_SIZE;
    j->records = get16(data + 6);
    return RLOG_OK;
}

int journal_next(struct journal *j, struct record *rec)
{
    const uint8_t *p = j->data + j->pos;
    size_t left = j->len - j->pos;

    if (left < RECORD_SIZE)
        return RLOG_ERR_TRUNCATED;
    rec->op = p[0];
    rec->key_len = p[1];
    rec->arg = (uint16_t)get16(p + 2);
    rec->data_len = (uint16_t)get16(p + 4);
    if (left - RECORD_SIZE < (size_t)rec->key_len + rec->data_len)
        return RLOG_ERR_TRUNCATED;
    rec->key = p + RECORD_SIZE;
    rec->data = rec->key + rec->key_len;
    j->pos += (size_t)RECORD_SIZE + rec->key_len + rec->data_len;
    return check_record(rec);
}
