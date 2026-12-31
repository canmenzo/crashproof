#include "rlog.h"

#include <string.h>

#include "print.h"
#include "record.h"
#include "snap.h"
#include "table.h"
#include "txn.h"
#include "value.h"

struct replay {
    struct table table;
    struct txn txn;
    struct snap_ring snaps;
    unsigned number; /* of the current record, counting from 1 */
    unsigned missing;
    FILE *out;
};

static int missing(struct replay *r, const struct record *rec)
{
    print_missing(r->out, r->number, rec);
    r->missing++;
    return RLOG_OK;
}

static int do_put(struct replay *r, const struct record *rec)
{
    struct entry *e = table_find(&r->table, rec->key, rec->key_len);
    int rc;

    if (!e)
        e = table_add(&r->table, rec->key, rec->key_len);
    if (!e)
        return RLOG_ERR_NOMEM;
    rc = value_store(e, rec->data, rec->data_len, rec->arg);
    return rc == RLOG_OK ? txn_touch(&r->txn, e) : rc;
}

static int do_del(struct replay *r, struct entry *e)
{
    txn_forget(&r->txn, e);
    table_drop(&r->table, e);
    return RLOG_OK;
}

static int do_rename(struct replay *r, struct entry *e, const struct record *rec)
{
    struct entry *old = table_find(&r->table, rec->data, rec->data_len);

    if (old)
        txn_forget(&r->txn, old);
    table_rename(&r->table, e, rec->data, rec->data_len);
    return txn_touch(&r->txn, e);
}

static int do_append(struct replay *r, struct entry *e, const uint8_t *data, uint32_t length)
{
    int rc;

    if (length > RLOG_VALUE_MAX - e->length)
        return RLOG_ERR_VALUE;
    rc = value_append(e, data, length);
    return rc == RLOG_OK ? txn_touch(&r->txn, e) : rc;
}

static int do_trunc(struct replay *r, struct entry *e, const struct record *rec)
{
    int rc = value_trunc(e, rec->arg);

    return rc == RLOG_OK ? txn_touch(&r->txn, e) : rc;
}

static int do_join(struct replay *r, const struct record *rec)
{
    struct entry *from = table_find(&r->table, rec->data, rec->data_len);
    struct entry *e;

    if (!from)
        return missing(r, rec);
    e = table_find(&r->table, rec->key, rec->key_len);
    if (!e)
        e = table_add(&r->table, rec->key, rec->key_len);
    if (!e)
        return RLOG_ERR_NOMEM;
    return do_append(r, e, from->value, from->length);
}

static int apply(struct replay *r, const struct record *rec)
{
    struct entry *e;

    switch (rec->op) {
    case OP_PUT:
        return do_put(r, rec);
    case OP_JOIN:
        return do_join(r, rec);
    case OP_SNAPSHOT:
        snap_take(&r->snaps, &r->table, r->number);
        return RLOG_OK;
    case OP_COMMIT:
        txn_commit(&r->txn);
        return RLOG_OK;
    }

    e = table_find(&r->table, rec->key, rec->key_len);
    if (!e)
        return missing(r, rec);
    switch (rec->op) {
    case OP_DEL:
        return do_del(r, e);
    case OP_RENAME:
        return do_rename(r, e, rec);
    case OP_APPEND:
        return do_append(r, e, rec->data, rec->data_len);
    default: /* OP_TRUNC */
        return do_trunc(r, e, rec);
    }
}

int rlog_replay(const uint8_t *data, size_t len, FILE *out)
{
    struct journal journal;
    struct record rec;
    struct replay r;
    int rc;

    rc = journal_open(&journal, data, len);
    if (rc != RLOG_OK)
        return rc;

    memset(&r, 0, sizeof(r));
    table_init(&r.table);
    txn_init(&r.txn);
    r.out = out;

    while (rc == RLOG_OK && r.number < journal.records) {
        r.number++;
        rc = journal_next(&journal, &rec);
        if (rc == RLOG_OK)
            rc = apply(&r, &rec);
    }

    if (rc == RLOG_OK) {
        print_snaps(out, &r.snaps);
        print_table(out, &r.table);
        fprintf(out, "%u records, %lu entries, %lu commits, %lu uncommitted, %u missing\n", r.number,
                (unsigned long)r.table.used, (unsigned long)r.txn.commits, (unsigned long)r.txn.count,
                r.missing);
    }
    txn_free(&r.txn);
    table_free(&r.table);
    return rc;
}
