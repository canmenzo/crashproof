#include "ops.h"

/*
 * Instructions, an opcode byte and its operand. Stack before and after, top on the right:
 *   HALT              stop
 *   INT8 v            - n          push a signed byte
 *   CONST k           - n          push an int constant
 *   GET n             - n          push a local
 *   SET n             n -          pop into a local
 *   DUP               n - n n
 *   DROP              n -
 *   SWAP              a b - b a
 *   ADD .. EQUAL      a b - n
 *   JUMP t            -
 *   ZERO t            n -          jump when n is 0
 *   EACH t            n -          when n is 0 or less, go on
 *                     n - m m      otherwise m is n - 1, and jump
 *   ITEM k            i - n        entry i of a list constant, counted around its end
 *   CALL f argc       args - n     built-in function
 *   PRINT             n -
 *   TEXT k            -            print a text constant
 * Constants, locals, functions and argc are u8. Jump targets are u16 little endian, from the start of the code.
 */
const struct vmx_op vmx_ops[OP_COUNT] = {
    [OP_HALT] = {"halt", ARG_NONE, 0, 0, 0, 0},
    [OP_INT8] = {"int8", ARG_INT8, 0, 0, 1, 0},
    [OP_CONST] = {"const", ARG_CONST, CONST_INT, 0, 1, 0},
    [OP_GET] = {"get", ARG_LOCAL, 0, 0, 1, 0},
    [OP_SET] = {"set", ARG_LOCAL, 0, 1, 0, 0},
    [OP_DUP] = {"dup", ARG_NONE, 0, 1, 2, 0},
    [OP_DROP] = {"drop", ARG_NONE, 0, 1, 0, 0},
    [OP_SWAP] = {"swap", ARG_NONE, 0, 2, 2, 0},
    [OP_ADD] = {"add", ARG_NONE, 0, 2, 1, 0},
    [OP_SUB] = {"sub", ARG_NONE, 0, 2, 1, 0},
    [OP_MUL] = {"mul", ARG_NONE, 0, 2, 1, 0},
    [OP_DIV] = {"div", ARG_NONE, 0, 2, 1, 0},
    [OP_REM] = {"rem", ARG_NONE, 0, 2, 1, 0},
    [OP_AND] = {"and", ARG_NONE, 0, 2, 1, 0},
    [OP_SHL] = {"shl", ARG_NONE, 0, 2, 1, 0},
    [OP_LESS] = {"less", ARG_NONE, 0, 2, 1, 0},
    [OP_EQUAL] = {"equal", ARG_NONE, 0, 2, 1, 0},
    [OP_JUMP] = {"jump", ARG_TARGET, 0, 0, 0, 0},
    [OP_ZERO] = {"zero", ARG_TARGET, 0, 1, 0, 0},
    [OP_EACH] = {"each", ARG_TARGET, 0, 1, 0, 2},
    [OP_ITEM] = {"item", ARG_CONST, CONST_LIST, 1, 1, 0},
    [OP_CALL] = {"call", ARG_CALL, 0, 0, 1, 0},
    [OP_PRINT] = {"print", ARG_NONE, 0, 1, 0, 0},
    [OP_TEXT] = {"text", ARG_CONST, CONST_TEXT, 0, 0, 0},
};

const struct vmx_func vmx_funcs[VMX_FUNCS] = {
    {"abs", 1},
    {"min", 2},
    {"max", 2},
    {"clamp", 3},
};

unsigned vmx_insn_size(uint8_t op)
{
    static const uint8_t sizes[] = {
        [ARG_NONE] = 1, [ARG_INT8] = 2, [ARG_CONST] = 2, [ARG_LOCAL] = 2, [ARG_TARGET] = 3, [ARG_CALL] = 3,
    };

    return sizes[vmx_ops[op].arg];
}

struct vmx_insn vmx_decode(const struct vmx_prog *prog, unsigned pc)
{
    const uint8_t *p = prog->code + pc;
    struct vmx_insn in = {p[0], 0, 0, pc + vmx_insn_size(p[0])};

    switch (vmx_ops[in.op].arg) {
    case ARG_INT8:
        in.a = p[1] < 128 ? p[1] : p[1] - 256;
        break;
    case ARG_CONST:
    case ARG_LOCAL:
        in.a = p[1];
        break;
    case ARG_TARGET:
        in.a = p[1] | p[2] << 8;
        break;
    case ARG_CALL:
        in.a = p[1];
        in.b = p[2];
        break;
    }
    return in;
}
