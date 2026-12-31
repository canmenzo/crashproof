#ifndef PRINT_H
#define PRINT_H

#include <stdio.h>

#include "record.h"
#include "snap.h"
#include "table.h"

/* Reports a record that names a key the table does not have. */
void print_missing(FILE *out, unsigned number, const struct record *rec);

void print_snaps(FILE *out, const struct snap_ring *ring);

/* Prints every entry: key, label, the start of the rest of the value, and counters. */
void print_table(FILE *out, const struct table *t);

#endif
