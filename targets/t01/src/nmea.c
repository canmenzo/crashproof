#include "nmea.h"

#include <ctype.h>
#include <string.h>

/*
 * One sentence per line:  $TYPE,field,field,...*HH
 * HH is the XOR of every character between '$' and '*', as two hex digits.
 */
#define FIELD_LEN 16

struct nmea_stats {
    unsigned ok;
    unsigned bad_checksum;
    unsigned malformed;
    unsigned unknown;
    unsigned fixes;
};

static const char *const gga_names[] = { "time", "lat", "ns", "lon", "ew", "fix", "sats" };
static const char *const rmc_names[] = { "time", "status", "lat", "ns", "lon", "ew", "knots", "course" };

static int hex_value(char c)
{
    if (c >= '0' && c <= '9')
        return c - '0';
    c = (char)toupper((unsigned char)c);
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    return -1;
}

/* Copies one field into field[] and returns the position of the separator after it. */
static const char *next_field(const char *p, const char *end, char *field)
{
    size_t n = 0;

    while (p < end && *p != ',') {
        if (n < FIELD_LEN - 1)
            field[n++] = *p;
        p++;
    }
    field[n] = '\0';
    return p;
}

static void put_field(FILE *out, const char *name, const char *field)
{
    fprintf(out, " %s=", name);
    for (; *field; field++)
        fputc(isprint((unsigned char)*field) ? *field : '?', out);
}

static void handle_sentence(const char *line, size_t len, struct nmea_stats *st, FILE *out)
{
    const char *star = memchr(line, '*', len);
    const char *end = line + len;
    const char *const *names = NULL;
    const char *p;
    char field[FIELD_LEN];
    unsigned nnames = 0, idx = 0;
    unsigned char sum = 0;
    int hi, lo;

    if (len < 2 || line[0] != '$' || !star || end - star != 3) {
        st->malformed++;
        return;
    }
    for (p = line + 1; p < star; p++)
        sum ^= (unsigned char)*p;
    hi = hex_value(star[1]);
    lo = hex_value(star[2]);
    if (hi < 0 || lo < 0 || (unsigned char)(hi * 16 + lo) != sum) {
        st->bad_checksum++;
        return;
    }

    p = next_field(line + 1, star, field);
    if (strcmp(field, "GPGGA") == 0) {
        names = gga_names;
        nnames = sizeof(gga_names) / sizeof(gga_names[0]);
    } else if (strcmp(field, "GPRMC") == 0) {
        names = rmc_names;
        nnames = sizeof(rmc_names) / sizeof(rmc_names[0]);
    } else {
        st->unknown++;
        return;
    }

    fputs(field + 2, out);
    while (p < star) {
        p = next_field(p + 1, star, field);
        if (idx < nnames) {
            put_field(out, names[idx], field);
            if (names == gga_names && idx == 5 && field[0] > '0' && field[0] <= '9')
                st->fixes++;
        }
        idx++;
    }
    fputc('\n', out);
    st->ok++;
}

int nmea_run(const uint8_t *data, size_t len, FILE *out)
{
    struct nmea_stats st;
    const char *p = (const char *)data;
    const char *end = p + len;

    memset(&st, 0, sizeof(st));
    while (p < end) {
        const char *nl = memchr(p, '\n', (size_t)(end - p));
        const char *stop = nl ? nl : end;
        size_t n = (size_t)(stop - p);

        if (n > 0 && p[n - 1] == '\r')
            n--;
        if (n > 0)
            handle_sentence(p, n, &st, out);
        p = nl ? nl + 1 : end;
    }
    if (st.ok + st.bad_checksum + st.malformed + st.unknown == 0)
        return NMEA_ERR_EMPTY;
    fprintf(out, "%u ok, %u bad checksum, %u malformed, %u unknown, %u with fix\n", st.ok,
            st.bad_checksum, st.malformed, st.unknown, st.fixes);
    return NMEA_OK;
}
