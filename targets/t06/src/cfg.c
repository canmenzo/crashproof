#include "cfg.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

/*
 * Binary config: "CF", version u8, then records.
 *   record: type u8, length u8, value
 * Numbers are big endian. Unknown record types are ignored.
 */
enum { T_HOST = 1, T_PORT = 2, T_TIMEOUT = 3, T_TAG = 4, T_FLAGS = 5 };

static int is_host_char(uint8_t c)
{
    return isalnum(c) || c == '-' || c == '.';
}

static int set_host(struct cfg *cfg, const uint8_t *val, uint8_t len)
{
    unsigned i;

    if (len == 0 || len >= CFG_HOST_MAX)
        return CFG_ERR_VALUE;
    for (i = 0; i < len; i++) {
        if (!is_host_char(val[i]))
            return CFG_ERR_VALUE;
        cfg->host[i] = (char)tolower(val[i]);
    }
    cfg->host[len] = '\0';
    return CFG_OK;
}

static int add_tag(struct cfg *cfg, const uint8_t *val, uint8_t len)
{
    char *tag;

    if (cfg->ntags == CFG_MAX_TAGS)
        return CFG_ERR_VALUE;
    tag = malloc((size_t)len + 1);
    if (!tag)
        return CFG_ERR_NOMEM;
    memcpy(tag, val, len);
    tag[len] = '\0';
    cfg->tags[cfg->ntags++] = tag;
    return CFG_OK;
}

static int set_record(struct cfg *cfg, uint8_t type, const uint8_t *val, uint8_t len)
{
    switch (type) {
    case T_HOST:
        return set_host(cfg, val, len);
    case T_PORT:
        if (len != 2)
            return CFG_ERR_VALUE;
        cfg->port = (uint16_t)((val[0] << 8) | val[1]);
        return cfg->port ? CFG_OK : CFG_ERR_VALUE;
    case T_TIMEOUT:
        if (len != 4)
            return CFG_ERR_VALUE;
        cfg->timeout_ms = ((uint32_t)val[0] << 24) | ((uint32_t)val[1] << 16) |
                          ((uint32_t)val[2] << 8) | val[3];
        return CFG_OK;
    case T_TAG:
        return add_tag(cfg, val, len);
    case T_FLAGS:
        if (len != 1)
            return CFG_ERR_VALUE;
        cfg->flags = val[0];
        return CFG_OK;
    default:
        return CFG_OK;
    }
}

int cfg_parse(const uint8_t *data, size_t len, struct cfg *cfg)
{
    size_t pos = 3;

    memset(cfg, 0, sizeof(*cfg));
    if (len < 3)
        return CFG_ERR_TRUNCATED;
    if (data[0] != 'C' || data[1] != 'F' || data[2] != 1)
        return CFG_ERR_MAGIC;
    cfg->version = data[2];
    cfg->timeout_ms = 30000;
    cfg->host = calloc(1, CFG_HOST_MAX);
    if (!cfg->host)
        return CFG_ERR_NOMEM;

    while (pos < len) {
        uint8_t type, vlen;
        int rc;

        if (len - pos < 2)
            return CFG_ERR_TRUNCATED;
        type = data[pos];
        vlen = data[pos + 1];
        pos += 2;
        if (len - pos < vlen)
            return CFG_ERR_TRUNCATED;
        rc = set_record(cfg, type, data + pos, vlen);
        if (rc != CFG_OK)
            return rc;
        pos += vlen;
    }
    return CFG_OK;
}

void cfg_free(struct cfg *cfg)
{
    unsigned i;

    free(cfg->host);
    cfg->host = NULL;
    for (i = 0; i < cfg->ntags; i++)
        free(cfg->tags[i]);
    cfg->ntags = 0;
}

void cfg_print(const struct cfg *cfg, FILE *out)
{
    unsigned i;

    fprintf(out, "version: %u\n", cfg->version);
    fprintf(out, "host: %s\n", cfg->host[0] ? cfg->host : "(unset)");
    fprintf(out, "port: %u\n", cfg->port);
    fprintf(out, "timeout_ms: %lu\n", (unsigned long)cfg->timeout_ms);
    fprintf(out, "flags:%s%s%s\n", (cfg->flags & CFG_FLAG_TLS) ? " tls" : "",
            (cfg->flags & CFG_FLAG_COMPRESS) ? " compress" : "",
            (cfg->flags & CFG_FLAG_VERBOSE) ? " verbose" : "");
    for (i = 0; i < cfg->ntags; i++) {
        const char *p;

        fprintf(out, "tag %u: ", i);
        for (p = cfg->tags[i]; *p; p++)
            fputc(isprint((unsigned char)*p) ? *p : '?', out);
        fputc('\n', out);
    }
}
