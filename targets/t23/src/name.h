#ifndef NAME_H
#define NAME_H

#include "wire.h"

#define ZNAME_MAX 255

/* Steps over the name at the read position. */
int zname_skip(struct zwire *w);

/* Returns the name at offset pos as dotted text in a new string, or NULL when out of memory. */
char *zname_text(const struct zwire *w, size_t pos);

/* Compares two names, ignoring case. */
int zname_equal(const char *a, const char *b);

#endif
