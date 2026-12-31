#ifndef TXN_H
#define TXN_H

#include <stddef.h>
#include <stdint.h>

#include "table.h"

/* The entries changed since the last commit, each one listed once. */
struct txn {
    struct entry **list;
    size_t count;
    size_t size;
    uint32_t commits;
};

void txn_init(struct txn *txn);
void txn_free(struct txn *txn);

/* Lists an entry as changed. */
int txn_touch(struct txn *txn, struct entry *e);

/* Takes an entry off the list. */
void txn_forget(struct txn *txn, struct entry *e);

/* Stamps the listed entries with the next commit number and empties the list. */
void txn_commit(struct txn *txn);

#endif
