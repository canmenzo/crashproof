#include "ops.h"

#include <stdlib.h>

#include "vmx.h"

/*
 * The code is read in order, twice. The first pass finds where instructions start and looks at their operands. The
 * second follows the stack: an instruction has the same number of slots in use however a run gets there, and
 * something before it in the code leads to it.
 */
#define STACK_MAX 250

/* Marks for offsets that have no stack depth. */
enum { NO_INSN = -1, NOT_SEEN = -2 };

struct pass {
    struct vmx_prog *prog;
    int16_t *marks; /* one per code byte: stack depth before the instruction there */
};

static int check_operand(const struct vmx_prog *prog, const struct vmx_insn *in)
{
    const struct vmx_op *op = &vmx_ops[in->op];
    unsigned a = (unsigned)in->a;

    switch (op->arg) {
    case ARG_CONST:
        return a < prog->const_count && prog->consts[a].kind == op->kind ? VMX_OK : VMX_ERR_OPERAND;
    case ARG_LOCAL:
        return a < prog->local_count ? VMX_OK : VMX_ERR_OPERAND;
    case ARG_CALL:
        return a < VMX_FUNCS && in->b == vmx_funcs[a].args ? VMX_OK : VMX_ERR_OPERAND;
    default:
        return VMX_OK;
    }
}

static int find_insns(struct pass *ps)
{
    const struct vmx_prog *prog = ps->prog;
    unsigned pc, i;

    for (i = 0; i < prog->code_len; i++)
        ps->marks[i] = NO_INSN;
    for (pc = 0; pc < prog->code_len;) {
        struct vmx_insn in;
        int rc;

        if (prog->code[pc] >= OP_COUNT)
            return VMX_ERR_OPCODE;
        if (prog->code_len - pc < vmx_insn_size(prog->code[pc]))
            return VMX_ERR_TRUNCATED;
        in = vmx_decode(prog, pc);
        rc = check_operand(prog, &in);
        if (rc != VMX_OK)
            return rc;
        ps->marks[pc] = NOT_SEEN;
        pc = in.next;
    }
    return VMX_OK;
}

/* Notes that a run can get to target with depth slots in use. */
static int lead_to(struct pass *ps, unsigned target, int depth)
{
    if (target >= ps->prog->code_len || ps->marks[target] == NO_INSN)
        return VMX_ERR_FLOW;
    if (ps->marks[target] == NOT_SEEN)
        ps->marks[target] = (int16_t)depth;
    if ((unsigned)depth > ps->prog->depth)
        ps->prog->depth = (unsigned)depth;
    return ps->marks[target] == depth ? VMX_OK : VMX_ERR_STACK;
}

static int follow_stack(struct pass *ps)
{
    struct vmx_prog *prog = ps->prog;
    struct vmx_insn in;
    unsigned pc;
    int rc = lead_to(ps, 0, 0);

    for (pc = 0; pc < prog->code_len && rc == VMX_OK; pc = in.next) {
        const struct vmx_op *op;
        int depth = ps->marks[pc];
        int pops;

        if (depth == NOT_SEEN)
            return VMX_ERR_FLOW;
        in = vmx_decode(prog, pc);
        op = &vmx_ops[in.op];
        pops = op->arg == ARG_CALL ? in.b : op->pops;
        if (depth < pops)
            return VMX_ERR_STACK;
        depth += op->pushes - pops;
        if (depth > STACK_MAX)
            return VMX_ERR_STACK;
        if ((unsigned)depth > prog->depth)
            prog->depth = (unsigned)depth;

        if (op->arg == ARG_TARGET)
            rc = lead_to(ps, (unsigned)in.a, depth + op->taken);
        if (rc == VMX_OK && in.op != OP_JUMP && in.op != OP_HALT)
            rc = lead_to(ps, in.next, depth);
    }
    return rc;
}

int vmx_verify(struct vmx_prog *prog)
{
    struct pass ps = {prog, malloc(prog->code_len * sizeof(int16_t))};
    int rc;

    if (!ps.marks)
        return VMX_ERR_NOMEM;
    rc = find_insns(&ps);
    if (rc == VMX_OK)
        rc = follow_stack(&ps);
    free(ps.marks);
    return rc;
}
