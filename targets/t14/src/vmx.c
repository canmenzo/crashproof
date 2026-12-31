#include "vmx.h"

#include <stdlib.h>
#include <string.h>

#include "prog.h"

int vmx_run(const uint8_t *data, size_t len, FILE *out)
{
    struct vmx_prog prog;
    int rc;

    memset(&prog, 0, sizeof(prog));
    rc = vmx_load(&prog, data, len);
    if (rc == VMX_OK)
        rc = vmx_verify(&prog);
    if (rc == VMX_OK) {
        vmx_list(&prog, out);
        rc = vmx_exec(&prog, out);
    }
    free(prog.consts);
    return rc;
}
