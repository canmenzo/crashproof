#include "fwpk.h"

#include <stdlib.h>

#include "config.h"
#include "image.h"
#include "layout.h"
#include "names.h"
#include "package.h"
#include "report.h"

static int scan_configs(const struct fw_package *pkg, const struct fw_layout *lay, const uint8_t *image)
{
    unsigned i;
    int rc = FWPK_OK;

    for (i = 0; rc == FWPK_OK && i < pkg->section_count; i++) {
        if ((pkg->sections[i].kind & 7) == FWPK_KIND_CONFIG)
            rc = config_scan(image + lay->extents[i].base, pkg->sections[i].size);
    }
    return rc;
}

int fwpk_dump(const uint8_t *data, size_t len, FILE *out)
{
    struct fw_package pkg;
    struct fw_names names;
    struct fw_layout lay;
    uint8_t *image = NULL;
    int rc;

    rc = package_open(&pkg, data, len);
    if (rc != FWPK_OK)
        return rc;
    rc = names_build(&names, &pkg);
    if (rc != FWPK_OK)
        return rc;

    layout_build(&lay, &pkg);
    rc = image_load(&image, &pkg, &lay);
    if (rc == FWPK_OK)
        rc = scan_configs(&pkg, &lay, image);
    if (rc == FWPK_OK)
        report_print(&pkg, &names, &lay, image, out);

    free(image);
    names_free(&names);
    return rc;
}
