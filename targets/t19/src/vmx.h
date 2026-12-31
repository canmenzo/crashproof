#ifndef VMX_H
#define VMX_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define VMX_OK 0
#define VMX_ERR_TRUNCATED -1
#define VMX_ERR_HEADER -2
#define VMX_ERR_CONST -3
#define VMX_ERR_OPCODE -4
#define VMX_ERR_OPERAND -5
#define VMX_ERR_FLOW -6
#define VMX_ERR_STACK -7
#define VMX_ERR_NOMEM -8
#define VMX_ERR_DIVIDE -9
#define VMX_ERR_STEPS -10

/* Loads a program, lists it and runs it. Everything it prints goes to out. */
int vmx_run(const uint8_t *data, size_t len, FILE *out);

#endif
