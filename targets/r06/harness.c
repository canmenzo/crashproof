#include <stddef.h>
#include <stdint.h>

#include "cJSON.h"

/* Input: a JSON text, not zero terminated. */
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    cJSON *json = cJSON_ParseWithLength((const char *)data, size);
    if (json) {
        cJSON_free(cJSON_PrintUnformatted(json));
        cJSON_Delete(json);
    }
    return 0;
}
