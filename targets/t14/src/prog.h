#ifndef PROG_H
#define PROG_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define VMX_LOCALS_MAX 32
#define VMX_TEXT_MAX 40
#define VMX_LIST_MAX 16

enum { CONST_INT = 1, CONST_TEXT = 2, CONST_LIST = 3 };

struct vmx_const {
    uint8_t kind;
    uint8_t count;        /* characters of a text, numbers of a list */
    const uint8_t *bytes; /* inside the program file */
};

struct vmx_prog {
    struct vmx_const *consts;
    unsigned const_count;
    const uint8_t *code;
    unsigned code_len;
    unsigned local_count;
    unsigned depth; /* stack slots a run needs */
};

/* Fills prog from a program file. */
int vmx_load(struct vmx_prog *prog, const uint8_t *data, size_t len);

/* Goes over the code once and works out what a run needs. */
int vmx_verify(struct vmx_prog *prog);

void vmx_list(const struct vmx_prog *prog, FILE *out);
void vmx_print_text(const struct vmx_const *text, FILE *out);

/* Runs the program from its first instruction to HALT. */
int vmx_exec(const struct vmx_prog *prog, FILE *out);

/* The number at position i of an int or list constant. */
int32_t vmx_const_int(const struct vmx_const *c, unsigned i);

#endif
