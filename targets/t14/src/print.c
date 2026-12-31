#include "ops.h"

#include <ctype.h>
#include <string.h>

void vmx_print_text(const struct vmx_const *text, FILE *out)
{
    char line[VMX_TEXT_MAX + 1];
    char *p;

    memcpy(line, text->bytes, text->count);
    line[text->count] = '\0';
    for (p = line; p < line + text->count; p++)
        if (!isprint((unsigned char)*p))
            *p = '?';
    fputs(line, out);
}

static void print_const(const struct vmx_const *c, FILE *out)
{
    unsigned i;

    if (c->kind == CONST_TEXT) {
        fputs(" \"", out);
        vmx_print_text(c, out);
        fputc('"', out);
        return;
    }
    for (i = 0; i < c->count; i++)
        fprintf(out, " %d", (int)vmx_const_int(c, i));
}

static void print_insn(const struct vmx_insn *in, FILE *out)
{
    const struct vmx_op *op = &vmx_ops[in->op];

    fputs(op->name, out);
    if (op->arg == ARG_CALL)
        fprintf(out, " %s", vmx_funcs[in->a].name);
    else if (op->arg == ARG_CONST)
        fprintf(out, " #%d", (int)in->a);
    else if (op->arg != ARG_NONE)
        fprintf(out, " %d", (int)in->a);
}

void vmx_list(const struct vmx_prog *prog, FILE *out)
{
    static const char *const kinds[] = {"?", "int", "text", "list"};
    unsigned i, pc;

    fprintf(out, "%u locals, %u constants, %u bytes of code\n", prog->local_count, prog->const_count,
            prog->code_len);
    for (i = 0; i < prog->const_count; i++) {
        fprintf(out, "#%u %s", i, kinds[prog->consts[i].kind]);
        print_const(&prog->consts[i], out);
        fputc('\n', out);
    }
    for (pc = 0; pc < prog->code_len;) {
        struct vmx_insn in = vmx_decode(prog, pc);

        fprintf(out, "%4u  ", pc);
        print_insn(&in, out);
        fputc('\n', out);
        pc = in.next;
    }
    fputs("run:\n", out);
}
