#ifndef PACKAGE_H
#define PACKAGE_H

#include <stddef.h>
#include <stdint.h>

/*
 * Firmware package, all numbers little endian.
 *
 * Header, 24 bytes:
 *    0  "FWPK"
 *    4  board u8             vendor in the high four bits, model in the low four
 *    5  sections u8          1 to 16
 *    6  names u8             1 to 255
 *    7  revision u8
 *    8  table offset u32     where the section table starts
 *   12  manifest offset u32
 *   16  manifest size u32
 *   20  entry u32            address in the unpacked image
 *
 * Section table entry, 16 bytes:
 *    0  kind u8              low three bits: code, data, config, ...
 *    1  encoding u8          0 raw, 1 run-length
 *    2  unit u8              log2 of the flash erase unit, 0 to 12
 *    3  name u8              index into the manifest
 *    4  offset u32           payload position in the package
 *    8  stored u32           payload size in the package
 *   12  size u32             payload size once unpacked, up to 65520
 *
 * Manifest: one record per name, length u8 (up to 40) and that many characters.
 *
 * The image holds the sections in table order. Each one starts where the
 * previous one ends and occupies whole erase units; unused flash reads 0xff.
 */
#define FWPK_SECTIONS_MAX 16
#define FWPK_SECTION_MAX 0xfff0u
#define FWPK_UNIT_MAX 12
#define FWPK_NAME_MAX 40

enum { FWPK_RAW = 0, FWPK_RLE = 1 };
enum { FWPK_KIND_CODE = 0, FWPK_KIND_DATA = 1, FWPK_KIND_CONFIG = 2 };

struct fw_section {
    uint8_t kind;
    uint8_t encoding;
    uint8_t unit;
    uint8_t name;
    uint32_t offset;
    uint32_t stored;
    uint32_t size;
};

struct fw_package {
    const uint8_t *data;
    size_t len;
    uint8_t board;
    uint8_t revision;
    uint8_t section_count;
    uint8_t name_count;
    uint32_t manifest_offset;
    uint32_t manifest_size;
    uint32_t entry;
    struct fw_section sections[FWPK_SECTIONS_MAX];
};

/* Reads the header, the section table and the outline of the manifest. */
int package_open(struct fw_package *pkg, const uint8_t *data, size_t len);

#endif
