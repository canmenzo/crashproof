#include "ops.h"

#include <stdlib.h>
#include <string.h>

#include "vmx.h"

#define STEPS_MAX 10000

/* Locals and stack share one block: the locals first, then the stack, growing up. */
struct vm {
    const struct vmx_prog *prog;
    int32_t *locals;
    int32_t *top; /* the next free slot */
    unsigned pc;
    FILE *out;
};

static void step_data(struct vm *vm, const struct vmx_insn *in)
{
    int32_t *top = vm->top;
    int32_t n;

    switch (in->op) {
    case OP_INT8:
        *top++ = in->a;
        break;
    case OP_CONST:
        *top++ = vmx_const_int(&vm->prog->consts[in->a], 0);
        break;
    case OP_GET:
        *top++ = vm->locals[in->a];
        break;
    case OP_SET:
        vm->locals[in->a] = *--top;
        break;
    case OP_DUP:
        n = top[-1];
        *top++ = n;
        break;
    case OP_DROP:
        top--;
        break;
    case OP_SWAP:
        n = top[-1];
        top[-1] = top[-2];
        top[-2] = n;
        break;
    }
    vm->top = top;
}

static int step_math(struct vm *vm, uint8_t op)
{
    int32_t b = *--vm->top;
    int32_t a = *--vm->top;
    int64_t n = 0;

    switch (op) {
    case OP_ADD:
        n = (int64_t)a + b;
        break;
    case OP_SUB:
        n = (int64_t)a - b;
        break;
    case OP_MUL:
        n = (int64_t)a * b;
        break;
    case OP_DIV:
    case OP_REM:
        if (b == 0)
            return VMX_ERR_DIVIDE;
        n = op == OP_DIV ? (int64_t)a / b : (int64_t)a % b;
        break;
    case OP_AND:
        n = a & b;
        break;
    case OP_SHL:
        n = (uint32_t)a << (b & 31);
        break;
    case OP_LESS:
        n = a < b;
        break;
    case OP_EQUAL:
        n = a == b;
        break;
    }
    *vm->top++ = (int32_t)(uint32_t)n;
    return VMX_OK;
}

static void step_flow(struct vm *vm, const struct vmx_insn *in)
{
    int32_t n;

    if (in->op == OP_JUMP) {
        vm->pc = (unsigned)in->a;
        return;
    }
    n = *--vm->top;
    if (in->op == OP_ZERO) {
        if (n == 0)
            vm->pc = (unsigned)in->a;
    } else if (n > 0) {
        *vm->top++ = n - 1;
        *vm->top++ = n - 1;
        vm->pc = (unsigned)in->a;
    }
}

static void step_item(struct vm *vm, unsigned k)
{
    const struct vmx_const *list = &vm->prog->consts[k];
    uint32_t i = (uint32_t)vm->top[-1];

    vm->top[-1] = vmx_const_int(list, i % list->count);
}

static void step_call(struct vm *vm, unsigned func, unsigned argc)
{
    int32_t args[VMX_ARGS_MAX];
    int32_t n;

    vm->top -= argc;
    memcpy(args, vm->top, argc * sizeof(args[0]));
    n = args[0];
    switch (func) {
    case 0:
        if (n < 0)
            n = (int32_t)(0 - (uint32_t)n);
        break;
    case 1:
        if (args[1] < n)
            n = args[1];
        break;
    case 2:
        if (args[1] > n)
            n = args[1];
        break;
    default:
        if (n < args[1])
            n = args[1];
        if (n > args[2])
            n = args[2];
        break;
    }
    *vm->top++ = n;
}

static int step(struct vm *vm, const struct vmx_insn *in)
{
    vm->pc = in->next;
    if (in->op >= OP_ADD && in->op <= OP_EQUAL)
        return step_math(vm, in->op);
    switch (in->op) {
    case OP_JUMP:
    case OP_ZERO:
    case OP_EACH:
        step_flow(vm, in);
        break;
    case OP_ITEM:
        step_item(vm, (unsigned)in->a);
        break;
    case OP_CALL:
        step_call(vm, (unsigned)in->a, in->b);
        break;
    case OP_PRINT:
        fprintf(vm->out, "%d\n", (int)*--vm->top);
        break;
    case OP_TEXT:
        vmx_print_text(&vm->prog->consts[in->a], vm->out);
        fputc('\n', vm->out);
        break;
    default:
        step_data(vm, in);
        break;
    }
    return VMX_OK;
}

int vmx_exec(const struct vmx_prog *prog, FILE *out)
{
    size_t slots = (size_t)prog->local_count + prog->depth;
    int32_t *block = calloc(slots ? slots : 1, sizeof(*block));
    struct vm vm = {prog, block, block, 0, out};
    unsigned steps;
    int rc = VMX_OK;

    if (!block)
        return VMX_ERR_NOMEM;
    vm.top += prog->local_count;
    for (steps = 0; rc == VMX_OK; steps++) {
        struct vmx_insn in = vmx_decode(prog, vm.pc);

        if (in.op == OP_HALT)
            break;
        rc = steps < STEPS_MAX ? step(&vm, &in) : VMX_ERR_STEPS;
    }
    if (rc == VMX_OK)
        fprintf(out, "%u steps\n", steps);
    free(block);
    return rc;
}
