#ifndef OPS_H
#define OPS_H

#include "prog.h"

enum {
    OP_HALT, OP_INT8, OP_CONST, OP_GET, OP_SET, OP_DUP, OP_DROP, OP_SWAP,
    OP_ADD, OP_SUB, OP_MUL, OP_DIV, OP_REM, OP_AND, OP_SHL, OP_LESS, OP_EQUAL,
    OP_JUMP, OP_ZERO, OP_EACH, OP_ITEM, OP_CALL, OP_PRINT, OP_TEXT,
    OP_COUNT
};

/* What follows the opcode byte. */
enum { ARG_NONE, ARG_INT8, ARG_CONST, ARG_LOCAL, ARG_TARGET, ARG_CALL };

struct vmx_op {
    const char *name;
    uint8_t arg;
    uint8_t kind;   /* for ARG_CONST, the kind of constant */
    uint8_t pops;   /* slots taken from the stack */
    uint8_t pushes; /* slots put back before the next instruction */
    uint8_t taken;  /* slots put back when it jumps */
};

struct vmx_func {
    const char *name;
    uint8_t args;
};

#define VMX_FUNCS 4
#define VMX_ARGS_MAX 3

struct vmx_insn {
    uint8_t op;
    int32_t a;
    uint8_t b;
    unsigned next; /* offset of the instruction after this one */
};

extern const struct vmx_op vmx_ops[OP_COUNT];
extern const struct vmx_func vmx_funcs[VMX_FUNCS];

/* Bytes an instruction takes, opcode included. */
unsigned vmx_insn_size(uint8_t op);

/* Takes the instruction at pc apart. */
struct vmx_insn vmx_decode(const struct vmx_prog *prog, unsigned pc);

#endif
