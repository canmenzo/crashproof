#ifndef RECORD_H
#define RECORD_H

#include <stddef.h>
#include <stdint.h>

/*
 * Journal of a small key-value store, all numbers little endian.
 *
 * Header, 8 bytes: "RLOG", version u8 (1), flags u8, record count u16.
 *
 * Record: op u8, key length u8, arg u16, data length u16, key, data.
 *
 *   1 PUT       data is the value; its first arg bytes are the label
 *   2 DEL
 *   3 RENAME    data is the new key; an entry stored under it is replaced
 *   4 APPEND    data is added to the end of the value
 *   5 TRUNC     arg is the new length of the value; a shorter value is left alone
 *   6 JOIN      data is the key of an entry whose value is added to the end of
 *               this one, which is created if needed
 *   7 SNAPSHOT  no key, no data; notes the state of the table
 *   8 COMMIT    no key, no data; everything changed since the last one is committed
 *
 * Keys are 1 to 32 bytes. A value holds up to 1024 bytes.
 */
#define RLOG_KEY_MAX 32
#define RLOG_VALUE_MAX 1024

enum {
    OP_PUT = 1,
    OP_DEL = 2,
    OP_RENAME = 3,
    OP_APPEND = 4,
    OP_TRUNC = 5,
    OP_JOIN = 6,
    OP_SNAPSHOT = 7,
    OP_COMMIT = 8
};

struct journal {
    const uint8_t *data;
    size_t len;
    size_t pos;
    unsigned records;
};

struct record {
    uint8_t op;
    uint8_t key_len;
    uint16_t arg;
    uint16_t data_len;
    const uint8_t *key;
    const uint8_t *data;
};

int journal_open(struct journal *j, const uint8_t *data, size_t len);

/* Reads the record at the current position and moves past it. */
int journal_next(struct journal *j, struct record *rec);

#endif
