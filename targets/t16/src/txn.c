#include "txn.h"

#include <stdlib.h>
#include <string.h>

#include "rlog.h"

void txn_init(struct txn *txn)
{
    memset(txn, 0, sizeof(*txn));
}

void txn_free(struct txn *txn)
{
    free(txn->list);
}

int txn_touch(struct txn *txn, struct entry *e)
{
    if (e->changed)
        return RLOG_OK;
    if (txn->count == txn->size) {
        size_t size = txn->size ? txn->size * 2 : 8;
        struct entry **list = realloc(txn->list, size * sizeof(*list));

        if (!list)
            return RLOG_ERR_NOMEM;
        txn->list = list;
        txn->size = size;
    }
    txn->list[txn->count++] = e;
    e->changed = 1;
    return RLOG_OK;
}

void txn_forget(struct txn *txn, struct entry *e)
{
    size_t i;

    for (i = 0; i < txn->count; i++) {
        if (txn->list[i] == e) {
            txn->list[i] = txn->list[--txn->count];
            break;
        }
    }
    e->changed = 0;
}

void txn_commit(struct txn *txn)
{
    size_t i;

    txn->commits++;
    for (i = 0; i < txn->count; i++) {
        txn->list[i]->commit = txn->commits;
        txn->list[i]->changed = 0;
    }
    txn->count = 0;
}
