#ifndef CFG_H
#define CFG_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define CFG_OK 0
#define CFG_ERR_TRUNCATED -1
#define CFG_ERR_MAGIC -2
#define CFG_ERR_VALUE -3
#define CFG_ERR_NOMEM -4

#define CFG_HOST_MAX 64
#define CFG_MAX_TAGS 8

#define CFG_FLAG_TLS 0x01
#define CFG_FLAG_COMPRESS 0x02
#define CFG_FLAG_VERBOSE 0x04

struct cfg {
    uint8_t version;
    char *host; /* lower case, NUL terminated */
    uint16_t port;
    uint32_t timeout_ms;
    uint8_t flags;
    char *tags[CFG_MAX_TAGS];
    unsigned ntags;
};

/* Always call cfg_free afterwards, also when parsing fails. */
int cfg_parse(const uint8_t *data, size_t len, struct cfg *cfg);
void cfg_free(struct cfg *cfg);
void cfg_print(const struct cfg *cfg, FILE *out);

#endif
