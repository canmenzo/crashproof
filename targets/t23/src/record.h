#ifndef RECORD_H
#define RECORD_H

#include <stdio.h>

#include "data.h"
#include "wire.h"

#define ZM_HEADER_SIZE 10
#define ZM_SECTIONS 3

#define ZR_WITHDRAW 0x01

struct zrec {
    char *name;
    struct zdata data;
    uint16_t ttl;
    uint8_t type;
    uint8_t flags;
};

struct zsection {
    struct zrec *recs;
    unsigned count;
};

struct zmsg {
    uint16_t id;
    uint8_t flags;
    struct zsection sections[ZM_SECTIONS];
};

/* Reads the record at the read position into rec, which starts out zeroed. */
int zrec_read(struct zwire *w, struct zrec *rec);

/* Releases what a record holds and zeroes it. */
void zrec_clear(struct zrec *rec);

/* Folds the records of a section that share a name and a type into one. */
int zmerge_section(struct zsection *sec);

void zprint_message(const struct zmsg *msg, FILE *out);

#endif
