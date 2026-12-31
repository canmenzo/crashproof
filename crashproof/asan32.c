/* Memory checks for the 32-bit build. AddressSanitizer has no runtime for wasm32, but clang can still
   insert its calls: this file answers them, for the heap and the NULL page, and never reuses a freed block. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#pragma clang attribute push(__attribute__((no_sanitize("kernel-address"))), apply_to = function)

#define REDZONE 1024 /* wide, so that a wild index does not land in the next block */
#define MAX_BLOCKS (1u << 20)
#define MAX_ALLOCATION (512u << 20) /* the same limit as max_allocation_size_mb in hands.py */

typedef struct {
    uint32_t start, size;
    int freed;
} block_t;

extern unsigned char __heap_base;
int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size);

static block_t blocks[MAX_BLOCKS];
static uint32_t count, top;

_Noreturn static void report(const char *bug, const char *what, uint32_t address, uint32_t size, const block_t *near)
{
    fprintf(stderr, "ERROR: AddressSanitizer: %s in the 32-bit build, where size_t and pointers have 4 bytes\n", bug);
    fprintf(stderr, "%s of size %u at 0x%08x", what, (unsigned)size, (unsigned)address);
    if (near)
        fprintf(stderr, ", %u bytes into a %u byte block", (unsigned)(address - near->start), (unsigned)near->size);
    fprintf(stderr, "\nSUMMARY: AddressSanitizer: %s\n", bug);
    __builtin_trap();
}

/* The last block that starts at or below an address. */
static block_t *find(uint32_t address)
{
    uint32_t low = 0, high = count;
    while (low < high) {
        uint32_t middle = low + (high - low) / 2;
        if (blocks[middle].start <= address)
            low = middle + 1;
        else
            high = middle;
    }
    return low ? &blocks[low - 1] : NULL;
}

static void check(uint32_t address, uint32_t size, const char *what)
{
    if (!size)
        return;
    if (address < 1024) /* the linker puts nothing there */
        report("SEGV", what, address, size, NULL);
    if (address < (uint32_t)&__heap_base && size <= (uint32_t)&__heap_base - address)
        return; /* stack and globals */
    block_t *block = find(address);
    if (!block)
        report("heap-buffer-overflow", what, address, size, NULL);
    if (block->freed && address - block->start < block->size)
        report("heap-use-after-free", what, address, size, block);
    if (address - block->start > block->size || size > block->size - (address - block->start))
        report("heap-buffer-overflow", what, address, size, block);
}

#define CALLBACKS(size) \
    void __asan_load##size(uint32_t address) { check(address, size, "READ"); } \
    void __asan_store##size(uint32_t address) { check(address, size, "WRITE"); }
CALLBACKS(1)
CALLBACKS(2)
CALLBACKS(4)
CALLBACKS(8)
CALLBACKS(16)
void __asan_loadN(uint32_t address, uint32_t size) { check(address, size, "READ"); }
void __asan_storeN(uint32_t address, uint32_t size) { check(address, size, "WRITE"); }
void __asan_handle_no_return(void) {}

void *__asan_memcpy(void *to, const void *from, size_t size)
{
    check((uint32_t)from, size, "READ");
    check((uint32_t)to, size, "WRITE");
    return memcpy(to, from, size);
}

void *__asan_memmove(void *to, const void *from, size_t size)
{
    check((uint32_t)from, size, "READ");
    check((uint32_t)to, size, "WRITE");
    return memmove(to, from, size);
}

void *__asan_memset(void *to, int byte, size_t size)
{
    check((uint32_t)to, size, "WRITE");
    return memset(to, byte, size);
}

void *malloc(size_t size)
{
    if (!top)
        top = ((uint32_t)&__heap_base + REDZONE + 15) & ~15u;
    uint32_t pages = __builtin_wasm_memory_size(0);
    uint64_t end = ((uint64_t)top + size + REDZONE + 15) & ~15ull;
    if (size > MAX_ALLOCATION || count == MAX_BLOCKS || end > UINT32_MAX)
        return NULL;
    uint32_t needed = (uint32_t)((end + 65535) / 65536);
    if (needed > pages && __builtin_wasm_memory_grow(0, needed - pages) == (size_t)-1)
        return NULL;
    void *start = (void *)top;
    blocks[count++] = (block_t){top, size, 0};
    memset(start, 0xbe, size < 4096 ? size : 4096); /* what ASan does, so that fresh memory is not zero */
    top = (uint32_t)end;
    return start;
}

void free(void *old)
{
    if (!old)
        return;
    block_t *block = find((uint32_t)old);
    if (!block || block->start != (uint32_t)old)
        report("bad-free", "free", (uint32_t)old, 0, block);
    if (block->freed)
        report("double-free", "free", (uint32_t)old, 0, block);
    block->freed = 1;
}

void *calloc(size_t members, size_t size)
{
    uint64_t bytes = (uint64_t)members * size;
    void *start = bytes > UINT32_MAX ? NULL : malloc((size_t)bytes);
    return start ? memset(start, 0, (size_t)bytes) : NULL;
}

void *realloc(void *old, size_t size)
{
    if (!old)
        return malloc(size);
    if (!size) { /* what ASan and glibc do */
        free(old);
        return NULL;
    }
    block_t *block = find((uint32_t)old);
    if (!block || block->start != (uint32_t)old || block->freed)
        report(block && block->freed ? "heap-use-after-free" : "bad-free", "realloc", (uint32_t)old, 0, block);
    void *start = malloc(size);
    if (start) {
        memcpy(start, old, size < block->size ? size : block->size);
        block->freed = 1;
    }
    return start;
}

int main(int argc, char **argv)
{
    static uint8_t input[1 << 20];
    FILE *file = argc > 1 ? fopen(argv[1], "rb") : NULL;
    if (!file)
        return 2;
    fprintf(stderr, "Running: %s\n", argv[1]); /* as libFuzzer does, sweep() in hands.py reads it */
    size_t size = fread(input, 1, sizeof input, file);
    fclose(file);
    uint8_t *data = malloc(size);
    memcpy(data, input, size);
    LLVMFuzzerTestOneInput(data, size);
    return 0;
}

#pragma clang attribute pop
